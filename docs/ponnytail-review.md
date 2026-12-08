# Your goal is:

a DevOps engineer or architect points gaugeloom at their IaC and gets "what to monitor in this stack" without thinking about it. Judged against that goal, the skill today has one strength and one conflict.

# The strength:

this is what makes it specific, not generic

Generic tools, like AWS recommended alarms or vendor templates, look at one resource at a time: "Lambda errors > 0". gaugeloom already does what they can't:

- Thresholds from the stack itself. Lambda duration is measured against its timeout. The queue age alarm fires at 80% of its retention. RDS storage is measured against its size.
- Links between resources. It knows a queue feeds this consumer, which has this DLQ. Journeys come from API routes. Existing alarms are built on, not duplicated.
- A reason for every alert. Each one carries threshold_why and threshold_source, which say why this alert exists in your stack.

#### Put all your effort here. This is the product.

#### The conflict: the workflow makes users think


| Today | What the goal needs |
| --- | --- |
| "The interview always happens… There is no cap" (SKILL.md) | No interview by default. Ask at most 3 things the code cannot know: how critical the service is, who is on call, and where alerts go. The SLO target is optional. |
| The preview is the approval gate, then edit, learn, --generalize | Show the result and let the user ask Claude for changes. "Make that a ticket" makes Claude edit overrides.yaml. There is nothing to learn and nothing to export. |
| The user picks the platform: CloudWatch, Grafana self-hosted, Cloud or EC2 | The engine picks and states its reason. recommend_platform already does this, so let its choice stand unless the user objects. |
| Evidence scan followed by confirming quotes | Claude reads the docs and uses any SLO it finds. It asks only when two documents disagree. |
| Three output stacks and an IaC patch in your naming style | CloudWatch alarms plus observability-design.md first. The report serves the architect, the alarms serve DevOps. Add the rest when someone asks for it. |

/gaugeloom:quick is already close to the right product. Make quick the default, and turn the interview into "refine".

What I'd do, in order. Mostly deletion, almost nothing new

1. Fix audit bugs 1–5. They live in the edit loop you would mostly delete anyway, so fix 1 and 3 now (1–3 lines each). The rest disappears with step 3.
2. Change defaults, not code.
   - Rewrite the SKILL.md hard rule to "quick run first, ask at most 3 questions".
   - Unanswered numbers keep their current behavior: the alarm waits and the report lists it. Keep "never invent a number". It is what keeps the output honest.
3. Delete the edit-and-learn loop. Remove the preview's export JavaScript, learn.py, --generalize and commands/learn.md. The preview becomes a read-only page.
4. Put the IaC patch, Prometheus and Grafana skins behind "not now". Keep the code if you like, but stop sending users through it by default.
5. Prove "specific, not generic" with one test. For each fixture stack, write down the alerts a senior SRE would expect, then assert that gaugeloom produces them and that each one cites an IaC value. This one test checks the whole promise of the skill.

What I'd skip

- New input formats.
- New outputs.
- An LLM-driven designer. Keeping the engine deterministic is right: the same stack must give the same base every time.
- Metrics or features nobody has asked for yet.

How you know it works

Run it on 3–5 real stacks that are not your fixtures. For each, count:

- alerts a reviewer would delete as noise,
- alerts they would add as missing,
- questions the user had to answer.

The goal is close to zero for all three. That number matters more than any new feature.

I did not check how many users depend on the interview or the editable preview today. If some do, do steps 3–4 behind a flag first rather than deleting outright.
