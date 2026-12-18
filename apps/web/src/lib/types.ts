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
