// Exact, local shortcuts remain usable during an offline presentation.
export function shortcut(text: string, no: string) {
  const targetCase = text
    .match(/(?:IA-APP-\d+-\d+|CASE-\d+)/i)?.[0]
    .toUpperCase();
  if (
    targetCase &&
    targetCase !== no &&
    targetCase !== "CASE-" + no.slice(-1).padStart(3, "0")
  )
    throw Error("Open the referenced case first.");
  const command = text
    .replace(/^(please )/i, "")
    .replace(/[.!。！]$/, "")
    .trim();
  const decision = command.match(
    /^(approve|reject|return|submit|clear) (?:case )?(?:IA-APP-\d+-\d+|CASE-\d+)$/i,
  );
  if (decision) return { action: decision[1].toLowerCase() };
  const ack = command.match(
    /^(acknowledge|ack|waive|request waiver for|确认异常|申请豁免)\s+([A-Z]\d+)\s*[:：]\s*(.+)$/i,
  );
  if (ack)
    return {
      action: /waiv|豁免/i.test(ack[1]) ? "waiver" : "ack",
      target: ack[2].toUpperCase(),
      reason: ack[3],
    };
  const clock = command.match(
    /^(?:advance (?:the )?(?:business )?clock (?:by )?|推进时间\s*)(\d+)\s*(?:hours?|h|小时)$/i,
  );
  if (clock) return { action: "advance_clock", value: clock[1] };
  const lower = command.match(
    /^(?:approve (?:at |for )?|lower to |降额批准\s*)(?:USD\s*|\$)?([\d,]+)\s*[:：]\s*(.+)$/i,
  );
  if (lower)
    return {
      action: "lower",
      value: lower[1].replaceAll(",", ""),
      reason: lower[2],
    };
  const policy = command.match(
    /^(?:use |apply |switch to |切换到)(strict|example|standard|full|严格|示例|标准|完整)(?: policy|口径|策略)?$/i,
  );
  if (policy)
    return {
      action: "policy",
      target: /strict|example|严格|示例/i.test(policy[1]) ? "strict" : "full",
      value: String(/strict|full|严格|完整/i.test(policy[1])),
    };
  if (/^(simulate|试算)/i.test(command)) return { action: "simulate" };
  const field = command.match(
    /^(correct|confirm|修改|确认)\s+(\S+\.(?:png|pdf))\s+([a-z_]+)(?:\s*=\s*(.+?)\s*[:：]\s*(.+))?$/i,
  );
  if (field)
    return {
      action: /confirm|确认/i.test(field[1]) ? "confirm" : "correct",
      target: field[2],
      field: field[3],
      value: field[4],
      reason: field[5],
    };
  const tab = ["Overview", "Findings", "Evidence", "Policy", "Audit"].find(
    (t) => "open " + t.toLowerCase() === command.toLowerCase(),
  );
  if (tab) return { action: "open", target: tab };
}
