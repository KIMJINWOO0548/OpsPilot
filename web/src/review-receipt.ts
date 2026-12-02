export type ReviewDocument = {
  evidence_id: string;
  source_id: string;
  source_version: string | number;
  locator: string;
  checksum: string;
  text: string;
  quote?: string;
};

export type ReviewAudit = {
  kind: string;
  actor: string | Record<string, unknown>;
  logged_at: string;
  approved_documents?: ReviewDocument[];
  details?: {
    from_approver?: string | null;
    to_approver?: string | null;
    reason?: string;
    receipt_id?: string;
    sha256?: string;
    fingerprint?: string;
  } | null;
};

export function findPdfReceipt(audits: ReviewAudit[], receiptId?: string) {
  if (!receiptId) return null;
  const event = audits.find(audit => audit.kind === 'PDF_CREATED' && audit.details?.receipt_id === receiptId);
  const sha256 = event?.details?.sha256;
  if (!event || typeof sha256 !== 'string' || !/^[a-f0-9]{64}$/.test(sha256)) return null;
  return {
    sha256,
    createdBy: typeof event.actor === 'string' ? event.actor : undefined,
    createdAt: event.logged_at,
  };
}
