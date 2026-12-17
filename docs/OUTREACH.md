# First external users (action checklist)

Not automated. Target **teams already arguing about a concrete future**, not “architecture in general.”

## Example problem shapes (5–10)

1. Edge cache vs legacy sessions  
2. Modular domain vs HTTP-in-domain  
3. Plugin marketplace vs keep-core-pure  
4. Monolith split vs modular monolith  
5. Event-driven vs request/response core  
6. Shared DB vs service-owned data  
7. GraphQL BFF vs REST-only  
8. Feature-flag chaos vs catalogued kill-switches  
9. “Docs-only ADR” vs scored morphometry  
10. Multi-repo template drift across services  

## Where to show

- Show HN  
- r/softwarearchitecture  
- Architecture / platform Discord or Slack communities  

Ask: *try to settle your open fork with a catalog; tell us where it broke* — not generic “feedback.”

## Draft — Show HN (not posted yet)

**Title:** Show HN: Forkcast – rank competing architecture futures by repo morphometry

**Body (short):**

```text
We kept arguing “edge cache vs legacy sessions” in docs. Forkcast makes each
future a catalog entry, scores the tree (paths / imports / symbols / negative
space), and ranks which future the code is becoming.

Deterministic: forkcast verify --determinism --fixtures
CI: uses: Gruver87/dup-forkcast@v0.4.6
Honesty: scores = resemblance, not audit PASS / readiness.

pip install dup-forkcast==0.4.6
https://github.com/Gruver87/dup-forkcast

Please try it on a real contested fork and tell us where it broke.
```

Do not auto-post; human ships the first outreach.
