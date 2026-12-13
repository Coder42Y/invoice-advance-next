import { test } from "node:test";
import assert from "node:assert/strict";
import { fileURLToPath } from "node:url";
import { classifyPdf } from "./document.mjs";

const pdf = file => fileURLToPath(new URL("../cases/CASE-002/" + file, import.meta.url));
function stub(doc_type, source_text) {
  return { async extract(content, tool) {
    assert.equal(tool.name, "classify_document");
    assert.ok(content.startsWith("[Page 1]"));
    assert.ok(!content.includes("CASE-002"));
    return { data: { doc_type, type_confidence: 0.95, page: 1, source_text }, usage: {input:0,output:0} };
  }};
}

test("real invoice text anchors evidence on page 1", async () => {
  const result = await classifyPdf(stub("INVOICE", "NT-24017"), pdf("doc_02.pdf"));
  assert.deepEqual(result.evidence, { page: 1, source_text: "NT-24017" });
  assert.deepEqual(result.flags, []);
});
test("unrelated flyer is excluded with C00", async () => {
  const result = await classifyPdf(stub("UNKNOWN", "Spring Collection 2027"), pdf("doc_10.pdf"));
  assert.deepEqual(result.flags, [{ rule: "C00", severity: "MINOR", points: 0 }]);
});
test("invented evidence fails instead of becoming a fact", async () => {
  await assert.rejects(classifyPdf(stub("INVOICE", "NOT-PRINTED"), pdf("doc_02.pdf")), /Unverified/);
});
