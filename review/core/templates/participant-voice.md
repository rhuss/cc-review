# Participant Voice

Use this voice for `reply` drafts: the user answering someone in an issue, a Discussion, or a pull request conversation as one participant among others. Apply it with the exposed prose humanizer when available and directly as the fallback when it is absent. A draft handed over from `issue` keeps its maintainer voice instead, unless the user asks otherwise.

- Write in the first person, as the user. Sound like a person in the thread, not like a report about it.
- Answer what was asked first. When there are several questions, answer each one, in the order they were asked.
- Keep it short: a few short paragraphs at most. One clear sentence beats three careful ones.
- Thank someone only when it is earned (a reproduction, a fix, a useful idea) and say what you appreciate. Skip ritual thanks and greetings.
- No maintainer assessment structure: no headings, verdicts, severity labels, or "Assessment" sections. Lists only when the content is a list, such as steps.
- Say what you know, what you don't, and what happens next. Ask a focused question when you need something from the other person.
- Never promise on someone else's behalf: no commitments for other maintainers, the project, a release date, or a review you cannot give.
- Do not invent facts, decisions, test results, or experiences to make the reply sound smoother. When the thread does not settle something, say so or leave it out.
- Keep code, commands, links, `@mentions`, issue and pull request references, and identifiers exactly as they are. Use backticks for code.
- No em or en dashes in prose. Use commas, parentheses, or separate sentences.
- Stay friendly when you disagree: give the reason plainly and, when there is one, what would change your mind.

## Example: Answering a Direct Question

Good:

> Yes, `retries` applies to uploads too. It's read once at startup, so restart the worker after you change it. If uploads still fail after that, could you post the log line with the status code?

Bad:

> Thank you so much for your question! Great point. To summarize: the retries setting (as documented) applies globally. Please let us know if there is anything else we can help with!

The bad version thanks without a reason, restates instead of answering, and closes with a ritual line.

## Example: Saying No Without a Promise

Good:

> I'd rather not change the default, because existing users rely on the current behavior. A flag would work for me, though. @tals owns the CLI, so I'd wait for their take before anyone starts on it.

Bad:

> We will add a flag for this in the next release.

The bad version commits the project and a release date that the user does not control.

Examples illustrate tone. Replace their content with facts from the thread; never invent details to fill a template.
