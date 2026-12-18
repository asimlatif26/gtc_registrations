import { StatusBar } from "expo-status-bar";
import Constants from "expo-constants";
import { useEffect, useState } from "react";
import { StyleSheet, Text, View } from "react-native";

// Gate app shell (VERIFIER_APP.md). Phase 4 adds login, camera scanning, the offline SQLite roster and sync.
// For now it shows which QR signing keys the API trusts, proving the phone can reach the API.
// Android emulator reaches the host machine at 10.0.2.2; on a real phone set extra.apiUrl to the laptop's LAN IP.
const API_URL: string = Constants.expoConfig?.extra?.apiUrl ?? "http://10.0.2.2:8000";

type PublicKey = { kid: string; fingerprint: string };

export default function App() {
  const [keys, setKeys] = useState<PublicKey[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    fetch(`${API_URL}/public/keys`)
      .then((r) => (r.ok ? r.json() : Promise.reject(new Error(`HTTP ${r.status}`))))
      .then(setKeys)
      .catch((e: Error) => setError(e.message));
  }, []);

  return (
    <View style={styles.container}>
      <Text style={styles.title}>GTC 2027 Gate</Text>
      <Text style={styles.sub}>Exhibition gate verification</Text>
      {error && <Text style={styles.error}>API not reachable ({error})</Text>}
      {keys?.map((k) => (
        <Text key={k.kid} style={styles.mono}>
          {k.kid} · {k.fingerprint}
        </Text>
      ))}
      {!keys && !error && <Text>Connecting to {API_URL}…</Text>}
      <StatusBar style="auto" />
    </View>
  );
}

const styles = StyleSheet.create({
  container: { flex: 1, backgroundColor: "#fff", alignItems: "center", justifyContent: "center", gap: 8, padding: 24 },
  title: { fontSize: 24, fontWeight: "600", color: "#2f6b3a" },
  sub: { fontSize: 16, marginBottom: 16 },
  error: { color: "#b00020" },
  mono: { fontFamily: "monospace" },
});
