# Collaboration protocol — Colorado Environmental Data Hub

This file describes how the Colorado Environmental Data Hub coordinates the people who work on it — today the PI and the **CUPIDS Lab undergraduate research team**, and any partner organization that joins later — without the coordination becoming heavier than the work. It is the operational complement to `CHARTER.md` (what we agreed) and `GOVERNANCE.md` (who may touch what). Keep the formality minimal and proportionate.

## Partnership lifecycle

Treat each contributor or partner relationship as having a lifecycle so that joining, contributing, and leaving are all deliberate rather than accidental.

- **Recruit** — identify people or organizations whose data or context the project needs and confirm the value is mutual.
- **Onboard** — agree the terms (below), grant the appropriate access tier from `GOVERNANCE.md`, walk the newcomer through the shared definitions in `CHARTER.md` and the contributor guide (`CONTRIBUTING.md`), and name their point of contact.
- **Maintain** — keep the agreed cadence, share back results and credit, and surface problems early through the remedy pathway in `GOVERNANCE.md` rather than letting them fester.
- **Wind down** — when someone leaves or the project ends, settle data retention and deletion (any Restricted-tier copy they hold is deleted per `GOVERNANCE.md`), honor any attribution still owed, and record what survives in `CHARTER.md`.

## Partner agreement essentials

If a partner organization joins, a short, readable memorandum of understanding should capture the few things that prevent disputes. Keep the terms symmetric. At minimum, agree:

- **Embargo** — findings about a partner's domain are not published before joint interpretation (`CHARTER.md`, "Collaborative interpretation").
- **Attribution** — partners are credited in outputs as collaborators; the citation in `README.md` names CUPIDS Lab; agreed before publication, not after.
- **Information-sharing** — the catalog and liberated datasets are public; Restricted-tier data (`GOVERNANCE.md`) is never redistributed.
- **Data governance** — which access tier applies to shared data, retention and deletion terms, and licensing, all cross-referenced to `GOVERNANCE.md`.

## Communication cadence

Agree a regular rhythm of contact so coordination does not depend on crises. Standing cadence: a **per-semester planning check-in** (scope for the term, which students take which tasks). Between-meeting questions and decisions run through GitHub issues (the source of truth) and the project manager. Decisions affecting a contributor or partner are surfaced to their named contact before they land. A predictable cadence keeps smaller voices — a single student, a part-time partner — informed without having to chase.

## Coordinator

One named person — the **coordinator / project manager** from `ROLES.md` — owns the working relationships, runs the cadence, and is the point of contact when something needs deciding.

- **Coordinator:** Brian Keegan, PI (@brianckeegan, brian.keegan@colorado.edu).

## Inclusive meetings and contribution

Meetings are one way to take part, not the only one, so nobody has to be in the room (or on the call) at a particular hour to count. The practice for every planning check-in and working session:

- **Materials in advance.** The agenda and anything to be decided (a draft rule, a PR, a data question) are posted on the relevant issue at least two working days before the meeting, so people can read at their own pace, use their own tools, and come with questions.
- **Notes and captions.** Video calls run with live captions on. Someone takes notes, and they are posted on the issue within two working days: decisions, who owns what, and open questions. A decision that affects the data is also logged in `decision-log.md`.
- **Asynchronous contribution counts the same.** A comment on the issue or PR before the decision is weighed like something said in the meeting. Nothing that changes the data, a shared definition or a partner's commitments is settled in a meeting without a chance to respond in writing afterward.
- **More than one way to speak.** Use the chat and the issue thread alongside voice; the facilitator invites quieter participants (a single student, a part-time partner) before closing a topic.
- **Accessible materials.** Share documents as text the reader can search, resize and read with a screen reader (Markdown or the repo's rendered docs), not as images of text; define acronyms on first use or link the [glossary](../reference/GLOSSARY.md); give figures alt text.
- **Ask, don't assume.** At the start of each term, the coordinator asks each participant what they need to take part (captions, a different meeting time, materials in another format, more lead time), and adjusts.

**Tell us what you need.** If any part of this project is hard for you to use or take part in — a document your screen reader can't parse, an unexplained term, a meeting time or format that doesn't work — open an issue or write to the coordinator (contact above). If you'd rather not raise it publicly, email is fine; requests are handled privately and are never a reason to exclude anyone. Unresolved concerns follow the remedy path in [`GOVERNANCE.md`](GOVERNANCE.md#remedy-and-escalation).

## Reporting recipe and caveats

When contributors or partners publish or report from the data, agree a common **reporting recipe** so the same figure is not described three incompatible ways. The recipe: name the dataset and its version (or DOI once deposited), the time window, the stations or basins in scope, and the units, and always pair a number with its caveats. The limitations that must travel with any public use: the data **describes and compares, it does not predict or establish causation**; provisional agency values can be revised; administrative records describe how water was administered, not the physical state of a stream; and each pipeline's README lists its own known issues. Collaborative interpretation precedes publication so domain context corrects misreadings before they reach an audience (`CHARTER.md`, "Collaborative interpretation").
