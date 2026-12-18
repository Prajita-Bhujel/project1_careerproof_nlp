import { CircleCheck, CircleDashed, Contrast, MapPin, Tag } from "lucide-react";
import type { EvidenceItem, EvidenceStrength } from "../api/types";
import { HighlightedText } from "../components/HighlightedText";
import { EVIDENCE_TYPE, STRENGTH } from "../lib/labels";

const STRENGTH_ICON = { direct: CircleCheck, indirect: Contrast, claim: Tag, none: CircleDashed } as const;

export function StrengthLabel({ strength }: { strength: EvidenceStrength | "none" }) {
  const s = STRENGTH[strength];
  const Icon = STRENGTH_ICON[strength];
  return (
    <span className={`strength ${s.className}`} title={s.hint}>
      <Icon aria-hidden="true" />
      {s.label}
    </span>
  );
}

const BASIS_NOTE: Record<string, string> = {
  alias: "Matched by an equivalent name",
  implied: "Matched through a tool that is built on it",
  related: "A related skill, not the same one",
  fuzzy: "Likely misspelling",
  phrase_overlap: "Matched by shared words",
  behavioral_cue: "Shown by an activity",
};

export function EvidenceTrace({ items, limit }: { items: EvidenceItem[]; limit?: number }) {
  if (!items.length) {
    return (
      <div className="no-evidence">
        <CircleDashed aria-hidden="true" />
        <div>
          <StrengthLabel strength="none" />
          <p style={{ marginTop: 6 }}>
            Every section of your CV was searched for this requirement and its equivalent names. If you do have this skill,
            the CV does not show it yet.
          </p>
        </div>
      </div>
    );
  }
  const shown = limit ? items.slice(0, limit) : items;
  return (
    <div className="evidence-list">
      {shown.map((item) => (
        <div key={item.id} className="evidence-item">
          <div className="evidence-top">
            <StrengthLabel strength={item.strength} />
            <span className="badge">{EVIDENCE_TYPE[item.evidence_type]}</span>
            {BASIS_NOTE[item.basis] && <span className="badge">{BASIS_NOTE[item.basis]}</span>}
            <span className="evidence-loc">
              <MapPin aria-hidden="true" />
              {item.location.label}
            </span>
          </div>
          <blockquote className="evidence-text">
            <HighlightedText text={item.source_text} spans={item.spans} />
          </blockquote>
          <p className="evidence-note">{item.note}.</p>
        </div>
      ))}
      {limit && items.length > limit && <p className="muted" style={{ fontSize: 13 }}>+ {items.length - limit} more piece(s) of evidence</p>}
    </div>
  );
}
