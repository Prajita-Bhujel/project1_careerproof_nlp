import { describe, expect, it } from "vitest";
import { createLineParser } from "../api/client";
import type { AnalysisReport } from "../api/types";
import { validateFile } from "../components/analyzer/Dropzone";
import { mergeSpans } from "../components/HighlightedText";
import { attentionOrder, buildIndex } from "../report/reportIndex";

describe("createLineParser", () => {
  it("emits only complete lines and keeps partial ones until more text arrives", () => {
    const lines: string[] = [];
    const parser = createLineParser((l) => lines.push(l));
    parser.push('{"type":"stage","key":"a"}\n{"type":"st');
    expect(lines).toEqual(['{"type":"stage","key":"a"}']);
    parser.push('age","key":"b"}\n');
    expect(lines).toHaveLength(2);
    parser.push('{"type":"result"}');
    parser.flush();
    expect(lines[2]).toBe('{"type":"result"}');
  });
});

describe("validateFile", () => {
  const file = (name: string, size: number) => new File([new Uint8Array(size)], name);
  it("accepts PDF, DOCX and TXT within the size limit", () => {
    expect(validateFile(file("cv.pdf", 1000))).toBeNull();
    expect(validateFile(file("CV.DOCX", 1000))).toBeNull();
    expect(validateFile(file("cv.txt", 10))).toBeNull();
  });
  it("rejects legacy .doc, other types, empty and large files", () => {
    expect(validateFile(file("cv.doc", 1000))).toMatch(/\.doc/);
    expect(validateFile(file("cv.png", 1000))).toMatch(/Unsupported/);
    expect(validateFile(file("cv.pdf", 0))).toMatch(/empty/);
    expect(validateFile(file("cv.pdf", 11 * 1024 * 1024))).toBeNull();
    expect(validateFile(file("cv.pdf", 13 * 1024 * 1024))).toMatch(/12 MB/);
  });
});

describe("mergeSpans", () => {
  it("merges overlapping highlight ranges", () => {
    const s = (start: number, end: number) => ({ start, end, term: "", requirement_id: null });
    expect(mergeSpans([s(10, 14), s(0, 5), s(3, 8), s(20, 20)])).toEqual([s(0, 8), s(10, 14)]);
  });
});

describe("attentionOrder", () => {
  it("puts required requirements first, then the ones that need most attention", () => {
    const req = (id: string, priority: "required" | "preferred") => ({
      id, name: id, normalized_name: id, category: "technical_skill" as const, priority, source_text: "", contexts: [],
      jd_section: null, related_terms: [], mentions: 1, extracted_by: "baseline" as const, details: {},
    });
    const ev = (id: string, status: AnalysisReport["evaluations"][number]["status"]) => ({
      requirement_id: id, status, confidence: "high" as const, evidence_ids: [], best_evidence_id: null, explanation: "",
      reasoning: [], gap_type: null, gap_reason: null, presentation_issues: [], recommended_action: "", in_skills_section: false,
    });
    const report = {
      requirements: [req("strong", "required"), req("missing", "required"), req("pref", "preferred"), req("claimed", "required")],
      evaluations: [ev("strong", "strongly_supported"), ev("missing", "missing"), ev("pref", "missing"), ev("claimed", "claimed_only")],
      evidence: [],
    } as unknown as AnalysisReport;
    expect(attentionOrder(buildIndex(report)).map((r) => r.id)).toEqual(["missing", "claimed", "strong", "pref"]);
  });
});
