# Invoice Advance Desk · 3-minute presentation

Use the **Recorded cases** button to avoid model latency. The browser opens a separate copy of the five cases. Start with Aisha Rahman, the Operations Officer.

## 0:00–0:45 · Evidence

> An officer normally spends two to three hours retyping and comparing trade documents. Here, the officer can start with the financing recommendation and trace it back to the source.

In CASE-002 open **NT-24019**. Show the two delivery notes. Select **DN-NT-9044** to highlight 9,000 KG on the original page. Open Overview again.

> The invoice covers 30,000 kilograms. Two delivery notes account for 27,000. Under the worked example policy we accept 90 percent of this invoice. The financing margin limits the final offer to $174,000.

## 0:45–1:20 · Agent workflow

Choose **Replay**. Speed up to 8× or drag the time control. Exit replay. Open the trade review and its cited sources. The Audit tab lists the timed steps and file classifications.

> This is a recording of a real run. The document model indexes the files. Specialist reviews investigate exceptions and cite the evidence. Code calculates amounts and scores. People decide.

## 1:20–2:20 · Prompt to approval

Enter one command per turn. The commands below work without a model connection.

```text
Simulate strict
Open Findings
Acknowledge T06: Checked both delivery notes
Submit
Advance the business clock by 5 hours
Switch to Dana
```

The simulation returns $99,000 without changing the active result. Point out the breached four-hour SLA. Press **Confirm switch**. Approval requires a fresh instruction.

```text
Approve this case
Open Audit
Export
```

> The maker has submitted the case. A different simulated identity approves it. The audit records the actor, reason and changes.

## 2:20–3:00 · Exceptions

Switch back to Aisha. Choose **CASE-005**. The printed total is $32,050. The two line items sum to $30,250. PE-3302 and a transport document are missing. The application remains in DOCS_REQUESTED. No approval is offered.

## Optional demonstrations

- **Waiver and reduced approval**. Reset CASE-002, use Full policy, then enter `Waive T06: Customer evidence reviewed`. Submit, switch to Dana, confirm, then `Lower to 95000: Limit exposure`. The original $174,000 recommendation remains visible. L2 and L3 remain required. Use Farid and Grace for those levels.
- **Field correction**. On an editable CASE-002 enter `Correct doc_09.pdf quantity = 12000: Demonstration adjustment`. The new proposal is $182,300. The printed evidence stays intact. Reset the case before presenting original values again.
- **Live**. On the Mac build, New Case → CASE-001 → Run Agent Team. Use only fictional files. Open-ended Copilot questions and live extraction may use paid inference. A live model run is separate from playback.
