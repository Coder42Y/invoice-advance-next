import { connect } from "./runtime.mjs";
import assert from "node:assert/strict";

const runtime = await connect(process.env.IA_RUNTIME);
console.log(runtime.info);
const tool = {
  name: "record_invoice", description: "Record invoice number and currency",
  parameters: { type: "object", properties: { number: {type:"string"}, currency: {type:"string"} },
    required: ["number","currency"], additionalProperties: false }
};
const result = await runtime.extract("COMMERCIAL INVOICE\nInvoice no. TEST-731\nTotal due USD 25.00", tool, AbortSignal.timeout(60000));
assert.deepEqual(result.data, { number: "TEST-731", currency: "USD" });
console.log(tool.name, result);
