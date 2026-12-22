# Live demo evidence

Save genuine screenshots and terminal output from a local run here.

Required captures:

1. R1 — authenticated guest sees their own room and checkout details.
2. R2 — proposed checkout timestamp and approval prompt before mutation.
3. R2 — booking JSON before and after approval.
4. R3 — request for room 204 is refused for guest in room 305.
5. R4 — unrelated weather request is declined.
6. Step limit — user-safe stop response with `MAX_AGENT_STEPS=2`.

Do not add fabricated UI screenshots, API keys, bearer tokens, approval grants,
or real guest data. Expected event sequences are in
[scenario-traces.md](../scenario-traces.md); recording instructions are in
[demo-script.md](../demo-script.md).
