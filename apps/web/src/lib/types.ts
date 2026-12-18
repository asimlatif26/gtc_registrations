export type Swatch = {
  hex: string;
  source_hex: string;
  share: number;
  chroma: number;
  contrast_white: number;
  darkened: boolean;
  similar_to: { institute: string; hex: string; delta_e: number }[];
};

export type ColourSuggestions = {
  swatches: Swatch[];
  recommended: string;
  fallback: boolean;
  warnings?: string[];
  applicant_choice?: string;
};

export type ApplicationStatus = "draft" | "applied" | "changes_requested" | "approved" | "rejected" | "suspended";

export type Application = {
  id: string;
  status: ApplicationStatus;
  institute: {
    id: string;
    name: string;
    short_name: string;
    short_code: string;
    type: string;
    city: string;
    email_domains: string[];
    require_institutional_email: boolean;
    lost_found_address: string;
    lost_found_phone: string;
    colour_hex: string | null;
    status: string;
  };
  focal: {
    title: string | null;
    full_name: string;
    designation: string;
    department: string;
    official_email: string;
    id_type: string;
    id_masked: string;
    mobile_last4: string;
  };
  seats_requested: number | null;
  seats_request_reason: string | null;
  seat_quota: number;
  join_code: string | null;
  join_link: string | null;
  has_logo: boolean;
  has_photo: boolean;
  colour_suggestions: ColourSuggestions | null;
  review_note: string | null;
  submitted_at: string | null;
  approved_at: string | null;
  history?: { at: string; action: string; data: Record<string, unknown> }[];
};

export type ColourCheck = {
  hex: string;
  contrast_white: number;
  passes_contrast: boolean;
  suggested_fix: string | null;
  similar_to: { institute: string; hex: string; delta_e: number }[];
};

export const STATUS_LABEL: Record<ApplicationStatus, string> = {
  draft: "Not submitted",
  applied: "Waiting for review",
  changes_requested: "Changes requested",
  approved: "Approved",
  rejected: "Not approved",
  suspended: "Suspended",
};

// --- Student registration (Phase 2) ------------------------------------------------------------------------------
export type RegistrationStatus =
  | "draft"
  | "submitted"
  | "waitlisted"
  | "changes_requested"
  | "approved"
  | "rejected"
  | "revoked"
  | "withdrawn";

export const REG_STATUS_LABEL: Record<RegistrationStatus, string> = {
  draft: "Not submitted",
  submitted: "Pending review",
  waitlisted: "Waitlisted",
  changes_requested: "Changes requested",
  approved: "Approved",
  rejected: "Not approved",
  revoked: "Cancelled",
  withdrawn: "Withdrawn",
};

export type JoinInfo = {
  institute: string;
  short_name: string;
  colour_hex: string | null;
  logo_url: string;
  require_institutional_email: boolean;
  email_domains: string[];
};

export type MyRegistration = {
  id: string;
  status: RegistrationStatus;
  status_message: string;
  institute: { name: string; short_name: string; colour_hex: string | null; logo_url: string | null };
  email: string;
  title: string | null;
  full_name: string;
  card_name: string | null;
  gender: "female" | "male" | "other" | null;
  nationality: string | null;
  city: string | null;
  id_type: "cnic" | "bform" | "passport";
  id_masked: string;
  mobile_last4: string;
  enrollment_no: string | null;
  department: string | null;
  programme: string | null;
  semester: string | null;
  days: number[];
  has_photo: boolean;
  has_student_card: boolean;
  institutional_email_verified: boolean;
  review_note: string | null;
  editable: boolean;
  submitted_at: string | null;
};

export type FocalOverview = {
  institute: { name: string; short_name: string; colour_hex: string | null };
  seat_quota: number;
  seats_used: number;
  seats_left: number;
  counts: Record<RegistrationStatus, number>;
  join_code: string | null;
  join_link: string | null;
  require_institutional_email: boolean;
  email_domains: string[];
  approval_closes_at: string | null;
};

export type FocalRow = {
  id: string;
  status: RegistrationStatus;
  category: "ST" | "FP";
  full_name: string;
  email: string;
  enrollment_no: string | null;
  department: string | null;
  programme: string | null;
  semester: string | null;
  days: number[];
  institutional_email_verified: boolean;
  has_photo: boolean;
  has_student_card: boolean;
  attendee_code: string | null;
  submitted_at: string | null;
  waitlisted_at: string | null;
  reviewed_at: string | null;
  review_note: string | null;
  handed_over_at: string | null;
};

export type FocalDetail = FocalRow & {
  title: string | null;
  gender: string | null;
  city: string | null;
  id_type: string;
  id_masked: string;
  mobile_last4: string;
};

export const EVENT_DAYS = [
  { n: 1, label: "Tue 19 Jan" },
  { n: 2, label: "Wed 20 Jan" },
  { n: 3, label: "Thu 21 Jan" },
];

export type SeatRequest = {
  id: string;
  requested_extra: number;
  reason: string | null;
  status: "pending" | "approved" | "partially_approved" | "rejected";
  granted: number | null;
  created_at: string;
  decided_at: string | null;
  institute?: { id: string; short_name: string; name: string };
  seat_quota?: number;
};

export type InstituteProfile = {
  name: string;
  short_name: string;
  short_code: string;
  colour_hex: string | null;
  logo_url: string | null;
  lost_found_address: string;
  lost_found_phone: string;
  email_domains: string[];
  approved_count: number;
};

export type AdminInstituteRow = {
  id: string;
  name: string;
  short_name: string;
  short_code: string;
  colour_hex: string | null;
  seat_quota: number;
  seats_used: number;
  join_code: string | null;
  require_institutional_email: boolean;
  counts: Record<RegistrationStatus, number>;
  pending_seat_request: { id: string; requested_extra: number; reason: string | null } | null;
  cards: CardStatus;
};

export type AdminRegistration = {
  id: string;
  status: RegistrationStatus;
  category: "ST" | "FP";
  full_name: string;
  email: string;
  id_masked: string;
  institute: string;
  event_institute_id: string;
  enrollment_no: string | null;
  attendee_code: string | null;
  approval_route: "focal" | "admin" | null;
  card_version: number | null;
  printed: boolean;
  handed_over_at: string | null;
  reissue_requested_at: string | null;
  reissue_request_reason: string | null;
};

export type SlipSummary = { blank: number; bound: number; voided: number; first: string | null; last: string | null };

export type PrintJob = {
  id: string;
  layout: string;
  layout_label: string;
  selection: string;
  cards: number;
  status: "queued" | "running" | "done" | "failed";
  error: string | null;
  file_name: string | null;
  created_at: string;
  finished_at: string | null;
};

export type CardStatus = { approved: number; printed: number; handed_over: number };

export type GatePerson = {
  id: string;
  status: RegistrationStatus;
  attendee_code: string;
  full_name: string;
  card_name: string | null;
  category: "ST" | "FP";
  institute: { short_code: string; short_name: string; name: string; colour_hex: string | null };
  department: string | null;
  programme: string | null;
  semester: string | null;
  enrollment_no: string | null;
  id_type: string;
  id_masked: string;
  days: number;
  card_version: number | null;
  handed_over: boolean;
  focal_person: { name: string; phone: string | null };
  has_photo: boolean;
};

export type GateCheck = {
  result: string;
  colour: "green" | "amber" | "red";
  message: string;
  credential: "card" | "slip" | null;
  slip_serial: string | null;
  slip_id: string | null;
  scanned_card_version: number | null;
  notes: string[];
  person: GatePerson | null;
  entries_today: { at: string; result: string }[];
  suggested_result: string;
};

export type DeskRow = {
  id: string;
  status: RegistrationStatus;
  status_label: string;
  category: "ST" | "FP";
  source: "online" | "onsite" | "admin";
  full_name: string;
  email: string;
  phone: string | null;
  id_masked: string;
  institute: string;
  institute_name: string;
  enrollment_no: string | null;
  attendee_code: string | null;
  days: number;
  card_version: number | null;
  printed: boolean;
  handed_over_at: string | null;
  handed_over_method: string | null;
  slip: { serial: string; valid_days: number; reason: string } | null;
  focal_person: { name: string; phone: string | null };
  has_photo: boolean;
};
