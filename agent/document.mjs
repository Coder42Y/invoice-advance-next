import { readFileSync } from "node:fs";
import { execFile } from "node:child_process";
import { promisify } from "node:util";

const schema = JSON.parse(readFileSync(new URL("../schemas/extraction_record.schema.json", import.meta.url)));
const types = schema.properties.doc_type.enum;
const tool = {
  name: "classify_document",
  description: "Classify by printed content. Quote a distinctive, exact, continuous phrase from the cited page. Use UNKNOWN for unrelated documents.",
  parameters: {
    type: "object", additionalProperties: false,
    properties: {
      doc_type: { type: "string", enum: types },
      type_confidence: { type: "number", minimum: 0, maximum: 1 },
      page: { type: "integer", minimum: 1 },
      source_text: { type: "string", minLength: 1 }
    },
    required: ["doc_type", "type_confidence", "page", "source_text"]
  }
};

export async function classifyPdf(runtime, path, signal) {
  const { stdout } = await promisify(execFile)("pdftotext", ["-layout", path, "-"], { signal });
  const pages = stdout.replace(/\f$/, "").split("\f");
  if (pages.some(page => !page.trim())) throw Error("OCR required for a page without text");
  const content = pages.map((page, i) => "[Page " + (i + 1) + "]\n" + page).join("\n");
  const { data, usage } = await runtime.extract(content, tool, signal);
  const { doc_type, type_confidence, page, source_text } = data;
  if (!types.includes(doc_type) || !Number.isFinite(type_confidence) || type_confidence < 0 || type_confidence > 1)
    throw Error("Invalid document classification");
  if (!Number.isInteger(page) || typeof source_text !== "string" || !source_text.trim() ||
      !pages[page - 1]?.includes(source_text)) throw Error("Unverified document evidence");
  return {
    doc_type, type_confidence, evidence: { page, source_text }, usage,
    flags: doc_type === "UNKNOWN" ? [{ rule: "C00", severity: "MINOR", points: 0 }] : []
  };
}
