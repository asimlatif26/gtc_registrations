// Gate app (VERIFIER_APP.md): sign in, download the attendee list, then scan offline. Each scan is verified on the
// phone (signature with the public key + the synced list), shows photo and full details, and the staff member
// admits or denies; entries queue on the phone and sync every 2 minutes when there is mobile data.
import "./src/polyfills";
import * as ed from "@noble/ed25519";
import { sha512 } from "@noble/hashes/sha2";
import { CameraView, useCameraPermissions } from "expo-camera";
import { StatusBar } from "expo-status-bar";
import { useCallback, useEffect, useRef, useState } from "react";
import { ActivityIndicator, Image, Pressable, ScrollView, StyleSheet, Text, TextInput, View } from "react-native";
import { ApiError, call, session } from "./src/api";
import { decide, type Decision } from "./src/offline";
import { verify } from "./src/qr";
import * as store from "./src/store";
import { loadKeys, pushEntries, sync } from "./src/sync";

ed.etc.sha512Sync = (...m) => sha512(ed.etc.concatBytes(...m));
const ed25519 = (pub: Uint8Array, msg: Uint8Array, sig: Uint8Array) => ed.verify(sig, msg, pub);
const WIPE_AFTER = Date.parse("2027-01-22T00:00:00+05:00"); // auto-wipe after the event (§6)
const DEVICE = `app-${Math.random().toString(36).slice(2, 10)}`;
const COLOURS = { green: "#15803d", amber: "#f59e0b", red: "#b91c1c" } as const;
const DAYS = ["19 Jan", "20 Jan", "21 Jan"];

type Me = { name: string; role: string; supervisor: boolean };
const newId = () => `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 12)}`;

export default function App() {
  const [phase, setPhase] = useState<"boot" | "login" | "syncing" | "ready">("boot");
  const [me, setMe] = useState<Me | null>(null);
  const [progress, setProgress] = useState("");
  const [error, setError] = useState<string | null>(null);

  const boot = useCallback(async () => {
    await store.open();
    if (Date.now() > WIPE_AFTER) {
      await store.wipe();
      await session.setToken(null);
    }
    if (!(await session.token())) return setPhase("login");
    try {
      setMe(await call<Me>("/verify/me", { timeoutMs: 5000 }));
    } catch (e) {
      if (e instanceof ApiError && e.status === 401) {
        await store.wipe();
        await session.setToken(null);
        return setPhase("login");
      }
      setMe({ name: (await store.getMeta("me_name")) ?? "Gate", role: "gate", supervisor: false }); // offline start
    }
    setPhase("ready");
  }, []);

  useEffect(() => {
    boot().catch((e) => setError(String(e)));
  }, [boot]);

  if (phase === "boot") return <Center><ActivityIndicator /></Center>;
  if (phase === "login")
    return (
      <Login
        error={error}
        onLogin={async (m) => {
          setMe(m);
          await store.setMeta("me_name", m.name);
          setPhase("syncing");
          try {
            await sync(true, setProgress);
            setPhase("ready");
          } catch (e) {
            setError(`Download failed: ${(e as Error).message}`);
            setPhase("login");
          }
        }}
      />
    );
  if (phase === "syncing")
    return (
      <Center>
        <ActivityIndicator size="large" />
        <Text style={s.p}>{progress || "Preparing…"}</Text>
      </Center>
    );
  return <Gate me={me!} onSignOut={async () => (await pushEntries().catch(() => 0), await store.wipe(), await session.setToken(null), setPhase("login"))} />;
}

function Login({ onLogin, error }: { onLogin: (m: Me) => void; error: string | null }) {
  const [api, setApi] = useState("");
  const [u, setU] = useState("");
  const [p, setP] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(error);
  useEffect(() => {
    session.apiUrl().then(setApi);
  }, []);
  return (
    <ScrollView contentContainerStyle={s.page}>
      <Text style={s.h1}>GTC 2027 Gate</Text>
      <Text style={s.p}>Sign in with your gate account. The attendee list downloads to this phone so scanning works offline.</Text>
      {err && <Text style={s.err}>{err}</Text>}
      <Text style={s.label}>Server</Text>
      <TextInput style={s.input} value={api} onChangeText={setApi} autoCapitalize="none" autoCorrect={false} />
      <Text style={s.label}>Username</Text>
      <TextInput style={s.input} value={u} onChangeText={setU} autoCapitalize="none" keyboardType="email-address" />
      <Text style={s.label}>Password</Text>
      <TextInput style={s.input} value={p} onChangeText={setP} secureTextEntry />
      <Btn
        label={busy ? "Signing in…" : "Sign in"}
        disabled={busy}
        onPress={async () => {
          setBusy(true);
          setErr(null);
          try {
            await session.setApiUrl(api);
            const r = await call<{ access_token: string }>("/auth/staff/login", { body: { username: u, password: p }, auth: false });
            await session.setToken(r.access_token);
            const m = await call<Me>("/verify/me");
            onLogin(m);
          } catch (e) {
            await session.setToken(null);
            setErr((e as Error).message);
          } finally {
            setBusy(false);
          }
        }}
      />
    </ScrollView>
  );
}

function Gate({ me, onSignOut }: { me: Me; onSignOut: () => void }) {
  const [perm, requestPerm] = useCameraPermissions();
  const [decision, setDecision] = useState<Decision | null>(null);
  const [photo, setPhoto] = useState<string | null>(null);
  const [code, setCode] = useState("");
  const [status, setStatus] = useState({ people: 0, queued: 0, admittedToday: 0, synced: "" });
  const [msg, setMsg] = useState<string | null>(null);
  const [reason, setReason] = useState("");
  const keys = useRef<Map<string, Uint8Array>>(new Map());
  const busy = useRef(false);

  const refreshStatus = useCallback(async () => {
    const c = await store.counts();
    setStatus({ ...c, synced: (await store.getMeta("synced_at")) ?? "" });
  }, []);

  useEffect(() => {
    loadKeys().then((k) => (keys.current = k));
    refreshStatus();
    const t = setInterval(() => {
      sync(false)
        .then(async () => {
          keys.current = await loadKeys();
          setMsg(null);
        })
        .catch((e) => setMsg(e instanceof ApiError && e.status === 401 ? "Account disabled: phone wiped." : "Offline: entries are queued."))
        .finally(refreshStatus);
    }, 120_000);
    return () => clearInterval(t);
  }, [refreshStatus]);

  const show = useCallback(async (d: Decision) => {
    setDecision(d);
    setPhoto(d.person?.has_photo ? await store.thumb(d.person.id) : null);
  }, []);

  const onToken = useCallback(
    async (token: string) => {
      if (busy.current || decision) return;
      busy.current = true;
      try {
        const r = verify(token, keys.current, Math.floor(Date.now() / 1000), ed25519);
        await show({ ...decide(r, store.lookup, new Date()), token } as Decision & { token: string });
      } finally {
        busy.current = false;
      }
    },
    [decision, show],
  );

  const checkOnline = async () => {
    const d = decision as Decision & { token?: string };
    try {
      const r = await call<{ colour: Decision["colour"]; message: string; result: string; notes: string[]; person: Decision["person"]; suggested_result: string }>(
        "/verify/check",
        { body: d.token ? { token: d.token } : { code: d.person?.attendee_code }, timeoutMs: 8000 },
      );
      await show({ ...d, colour: r.colour, message: `${r.message} (checked online)`, result: r.result, notes: r.notes, person: r.person ?? d.person, suggested: r.suggested_result, checkOnline: false });
    } catch {
      setMsg("No connection: ask a supervisor or the help desk.");
    }
  };

  const log = async (result: string, override_reason?: string) => {
    if (!decision) return;
    await store.queueEntry({
      client_id: newId(),
      registration_id: decision.person?.id ?? null,
      card_version: decision.scannedVersion ?? decision.person?.card_version ?? null,
      credential: decision.credential ?? "card",
      result,
      scanned_at: new Date().toISOString(),
      device_id: DEVICE,
      offline: true,
      override_reason: override_reason ?? null,
    });
    setDecision(null);
    setReason("");
    setCode("");
    refreshStatus();
    pushEntries().then(refreshStatus).catch(() => {});
  };

  const header = (
    <View style={s.bar}>
      <Text style={s.small}>
        {me.name}
        {me.supervisor ? " (supervisor)" : ""} · {status.people} on list · queued {status.queued} · admitted {status.admittedToday}
      </Text>
      <Pressable onPress={onSignOut}>
        <Text style={[s.small, s.link]}>Sign out</Text>
      </Pressable>
    </View>
  );

  if (decision) {
    const p = decision.person;
    const green = decision.colour === "green";
    return (
      <ScrollView contentContainerStyle={s.page}>
        {header}
        <View style={[s.banner, { backgroundColor: COLOURS[decision.colour] }]}>
          <Text style={[s.bannerText, decision.colour === "amber" && { color: "#000" }]}>{decision.message}</Text>
          {decision.notes.map((n) => (
            <Text key={n} style={[s.note, decision.colour === "amber" && { color: "#000" }]}>{n}</Text>
          ))}
        </View>
        {p && (
          <>
            <View style={s.row}>
              {photo ? <Image source={{ uri: photo }} style={s.photo} /> : <View style={[s.photo, { backgroundColor: "#ddd" }]} />}
              <View style={{ flex: 1, gap: 4 }}>
                <Text style={s.name}>{p.full_name}</Text>
                <Text style={[s.chip, { backgroundColor: p.institute.colour_hex ?? "#1F5F3A" }]}>{p.institute.short_name}</Text>
                <Text>{p.category === "FP" ? "Focal Person" : "Student"}</Text>
                <Text style={s.mono}>
                  {p.attendee_code} · v{decision.scannedVersion ?? p.card_version}
                </Text>
                <Text style={{ fontWeight: "600" }}>{decision.credential === "slip" ? `Paper slip ${decision.slip?.serial ?? ""}` : "Card"}</Text>
              </View>
            </View>
            <Detail k="Institute" v={p.institute.name} />
            <Detail k="Studies" v={[p.programme, p.department, p.semester && `sem ${p.semester}`].filter(Boolean).join(", ")} />
            <Detail k="Enrollment" v={p.enrollment_no ?? "—"} />
            <Detail k="CNIC/B-Form" v={p.id_masked} mono />
            <Detail k="Days" v={DAYS.filter((_, i) => p.days & (1 << i)).join(", ")} />
            <Detail k="Focal person" v={`${p.focal_person.name} ${p.focal_person.phone ?? ""}`} />
          </>
        )}
        {decision.checkOnline && <Btn label="Check online" onPress={checkOnline} />}
        <View style={s.row}>
          {green && <Btn label="Admit" onPress={() => log(decision.suggested)} style={{ flex: 1 }} />}
          <Btn label={green ? "Deny" : "Deny entry"} danger onPress={() => log(green ? "denied_invalid" : decision.suggested)} style={{ flex: 1 }} />
        </View>
        {!green && me.supervisor && p && (
          <View style={s.card}>
            <Text style={s.label}>Supervisor override (logged)</Text>
            <TextInput style={s.input} value={reason} onChangeText={setReason} placeholder="Reason, e.g. checked CNIC" />
            <Btn label="Admit with override" disabled={reason.trim().length < 3} onPress={() => log("manual_override", reason)} />
          </View>
        )}
      </ScrollView>
    );
  }

  return (
    <View style={{ flex: 1 }}>
      <StatusBar style="light" />
      <View style={{ paddingTop: 40, paddingHorizontal: 12 }}>{header}</View>
      {msg && <Text style={[s.err, { paddingHorizontal: 12 }]}>{msg}</Text>}
      {!perm?.granted ? (
        <Center>
          <Text style={s.p}>The camera is needed to scan cards.</Text>
          <Btn label="Allow camera" onPress={requestPerm} />
        </Center>
      ) : (
        <CameraView
          style={{ flex: 1 }}
          facing="back"
          barcodeScannerSettings={{ barcodeTypes: ["qr"] }}
          onBarcodeScanned={({ data }) => onToken(data)}
        />
      )}
      <View style={[s.row, { padding: 12 }]}>
        <TextInput style={[s.input, { flex: 1 }]} value={code} onChangeText={setCode} placeholder="Or type card code" autoCapitalize="characters" />
        <Btn
          label="Check"
          onPress={async () => {
            const c = code.trim().toUpperCase();
            const person = store.lookup.personByCode(c);
            if (!person) return show({ result: "unknown_offline", colour: "red", message: "Code not on this phone's list", credential: "card", notes: [], suggested: "denied_invalid", checkOnline: true });
            const d = decide({ verdict: "ok", tag: "GTC1", payload: { t: person.card_token_id ?? "", c, v: person.card_version ?? 1, d: person.days } }, store.lookup, new Date());
            await show({ ...d, notes: [...d.notes, "Typed code: check the photo carefully"] });
          }}
        />
      </View>
    </View>
  );
}

function Detail({ k, v, mono }: { k: string; v: string; mono?: boolean }) {
  return (
    <View style={s.detail}>
      <Text style={s.dk}>{k}</Text>
      <Text style={[s.dv, mono && s.mono]}>{v}</Text>
    </View>
  );
}

function Btn({ label, onPress, disabled, danger, style }: { label: string; onPress: () => void; disabled?: boolean; danger?: boolean; style?: object }) {
  return (
    <Pressable onPress={onPress} disabled={disabled} style={[s.btn, danger && { backgroundColor: COLOURS.red }, disabled && { opacity: 0.5 }, style]}>
      <Text style={s.btnText}>{label}</Text>
    </Pressable>
  );
}

function Center({ children }: { children: React.ReactNode }) {
  return <View style={[s.page, { flex: 1, alignItems: "center", justifyContent: "center" }]}>{children}</View>;
}

const s = StyleSheet.create({
  page: { padding: 16, paddingTop: 48, gap: 10, backgroundColor: "#fff", flexGrow: 1 },
  h1: { fontSize: 24, fontWeight: "700", color: "#1F5F3A" },
  p: { fontSize: 15, color: "#333" },
  err: { color: "#b91c1c" },
  label: { fontWeight: "600", marginTop: 6 },
  input: { borderWidth: 1, borderColor: "#ccc", borderRadius: 6, paddingHorizontal: 10, paddingVertical: 8, fontSize: 16, backgroundColor: "#fff" },
  btn: { backgroundColor: "#166534", borderRadius: 6, paddingVertical: 14, paddingHorizontal: 18, alignItems: "center" },
  btnText: { color: "#fff", fontWeight: "700", fontSize: 16 },
  bar: { flexDirection: "row", justifyContent: "space-between", alignItems: "center", gap: 8 },
  small: { fontSize: 12, color: "#444" },
  link: { textDecorationLine: "underline" },
  banner: { borderRadius: 8, padding: 14 },
  bannerText: { color: "#fff", fontSize: 22, fontWeight: "800" },
  note: { color: "#fff", fontSize: 14 },
  row: { flexDirection: "row", gap: 10 },
  photo: { width: 140, height: 175, borderRadius: 6 },
  name: { fontSize: 20, fontWeight: "700" },
  chip: { color: "#fff", fontWeight: "700", paddingHorizontal: 6, paddingVertical: 2, borderRadius: 4, alignSelf: "flex-start", overflow: "hidden" },
  mono: { fontFamily: "monospace" },
  detail: { flexDirection: "row", gap: 8 },
  dk: { width: 110, color: "#666" },
  dv: { flex: 1 },
  card: { borderWidth: 1, borderColor: "#ddd", borderRadius: 8, padding: 12, gap: 6 },
});
