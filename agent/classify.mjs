import { resolve } from "node:path";
import { connect } from "./runtime.mjs";
import { classifyPdf } from "./document.mjs";

if (process.argv.length !== 3) throw Error("Usage: node classify.mjs <pdf>");
const runtime = await connect(process.env.IA_RUNTIME);
const result = await classifyPdf(runtime, resolve(process.argv[2]), AbortSignal.timeout(60000));
console.log(JSON.stringify({ model: runtime.info.id, ...result }, null, 2));
