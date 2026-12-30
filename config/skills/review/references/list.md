# The form of the list

One file holds the whole review. The coordinator hands out its packages, and an engineer reads its package here. Neither of them can ask you. Keep the order of the parts. Write in the language of your task. Paths, names of branches and messages of commits stay in the language of the project.

## The frame

```markdown
# Review of <project>, <date>

- **Reviewed:** <the whole repository, a part, or what changed since a commit>, at commit `<commit>`
- **Checks:** <each one with its result, such as "lint and types clean, 212 tests passed">
- **Findings:** <n> High, <n> Medium, <n> Low, in <n> packages
- **Not looked at:** <what was left out, such as the versions of packages>

| Finding | Package | Angle | Weight | Place | In a few words | Decision |
|---|---|---|---|---|---|---|
| 1 | 1 | Security | High | `<path>:<line>` | <the fault> | <the letter of the open decision that it waits for, or nothing> |

## How to work through it

- One thread for each package, in the order below. A package that needs another one waits until the result of that one was confirmed.
- One commit for each finding.
- Look at each finding in the code of today before you build it. When it is wrong or already mended, leave it out and say why in the answer.
- A new test fails without the change.
- Build nothing that is not in the list. A new finding goes into the answer.
- An open decision is settled before its package begins. The coordinator puts all of them to the person at once.

## Open decisions

**A. <the question in one sentence>** Findings <numbers>.
(a) <One way to go, with what it costs.> (b) <Another one, with what it costs.>
Advice: <one of them, with the reason>.

## Package 1: <subject>

- **Aim:** <one sentence>
- **Needs first:** <nothing, or package n>
- **Files:** <the files that it changes>
- **Checks:** <the commands>

### 1. Security, Medium, confirmed

- **Where:** `<path>:<line>`, `<function or class>`
- **Fault:** <what is wrong, in one or two sentences>
- **How it shows:** <the input or the order of steps, and what goes wrong>
- **Evidence:** <the code itself, or what was run and what came out>
- **Change:** <so exact that nobody has to judge>
- **Test:** <the test that proves it>
- **Must stay:** <what has to be the same afterwards, if anything>
- **Decision:** <the letter of the open decision that it waits for, if there is one>

## Package 4: <a change of the structure>

<The same, and for each finding also:>

- **Size:** S, M or L
- **Risk:** <what could change in the behaviour, an interface or stored data>
- **Move:** <from where to where, and which imports follow>
- **Compare:** <what has to be equal before and after, such as the help of the command line>

## Left out on purpose

<What was thought of and not proposed, each with its reason.>

## Checked and in order

<One line for each thing that was checked without a finding.>

## Done

| Package | Thread | What was left out and why |
|---|---|---|
```

## What makes a finding good

- **The number** is the same everywhere. Finding 14 stays finding 14. An open decision has a letter, so that nobody takes one for the other.
- **The place** has the path, the line and the name of the function, since lines move.
- **One change** for each finding. Two changes that do not need each other are two findings.
- **A change, no direction.** "Refuse the request when the start is later than the end" can be built. "Improve the check" cannot.
- **A plausible finding** says what would settle it.
- **An answer of a person** stands in the list in the words of that person, with the date.

## An example

> ### 7. Bug, Low, confirmed
>
> - **Where:** `orders/pages.py:212`, `list_orders`
> - **Fault:** A page begins behind the time of the last order. It leaves out others of the same time.
> - **How it shows:** Two orders come in the same second and fall on two pages. The second one is never listed.
> - **Evidence:** `if order.received > last.received:`. Tried with two orders of equal time and one on each page.
> - **Change:** Compare the time and the number of the order together.
> - **Test:** Two orders of equal time, one on each page. Each one comes once.
