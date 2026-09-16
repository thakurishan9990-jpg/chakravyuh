export type Verdict = "YES" | "MAYBE" | "NO";
export type RiskTier = "High risk" | "Review" | "Safe";
export type ReputationVerdict = "high_risk" | "caution" | "clean";

export interface Transaction {
  id: number;
  sender: string;
  receiver: string;
  amount: number;
  type: "deposit" | "payout";
  timestamp: string;
  is_scam: number;
  scheme_id: string | null;
  category: string;
  city: string | null;
  lat: number | null;
  lon: number | null;
}

export interface Account {
  account: string;
  verdict: Verdict;
  confidence: number;
  risk_score: number;
  risk_tier: RiskTier;
  rule_score: number;
  ml_score: number;
  ratio_consistency: number;
  dominant_payout_ratio: number;
  payout_ratio_match_count: number;
  impossible_trips: number;
  distinct_cities: number;
  high_risk_txn_share: number;
  median_hold_hours: number;
  passthrough_ratio: number;
  same_day_turnover: number;
  new_counterparties_per_day: number;
  fan_in_out_ratio: number;
  is_scam: number;
  reasons: string[];
}

export interface Metrics {
  precision: number;
  recall: number;
  fpr: number;
  f1: number;
  true_positives: number;
  false_positives: number;
  false_negatives: number;
  true_negatives: number;
  total_accounts: number;
  flagged: number;
}

export interface SweepRow {
  threshold: number;
  precision: number;
  recall: number;
  fpr: number;
  flagged: number;
}

export interface Diagnostics {
  has_data: boolean;
  ground_truth_operators?: number;
  geo_enrichment?: boolean;
  distinct_categories?: number;
  feature_columns?: number;
  total_transactions?: number;
  total_accounts?: number;
}

export interface VpaReputation {
  vpa: string;
  verdict: ReputationVerdict;
  reputation_score: number;
  reasons: string[];
  source: string;
  disclaimer: string;
}

export interface SimulateResult {
  loaded: number;
  scam_labeled: number;
  scam_pct: number;
}

export type Recommendation = "escalate" | "dismiss" | "needs_more_data";

export interface EvidenceSignal {
  signal: string;
  value: number | null;
  threshold: string;
  meaning?: string;
  status?: string;
}

export interface EvidenceComparison {
  compared_to: string;
  peer_risk_score: number;
  signals_in_common: string[];
  signals_peer_has_that_this_lacks: string[];
  overlap_ratio: number;
}

export interface EvidencePacket {
  account: string;
  risk_score: number;
  rule_score: number;
  ml_score: number;
  verdict: Verdict;
  confidence: number;
  tier: string;
  signals_fired: EvidenceSignal[];
  signals_near_miss: EvidenceSignal[];
  signals_silent: string[];
  layer_disagreement: number;
  disagreement_note?: string;
  activity?: Record<string, unknown>;
  comparison?: EvidenceComparison;
}

export interface CaseNote {
  account: string;
  recommendation: Recommendation;
  confidence: number;
  headline: string;
  rationale: string;
  what_would_settle_it: string;
  priority: number;
  source: "model" | "template_fallback" | "error";
  fallback_reason?: string;
  evidence?: EvidencePacket;
}
