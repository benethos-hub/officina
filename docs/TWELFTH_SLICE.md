# The twelfth slice

Written 2026-12-30. This file is the design of the twelfth slice of
Officina: users, the sign-in and the profile of a person. It is a
proposal. Nothing of it is built. [IDEAS.md](IDEAS.md) holds the
ideas of the project, and [CLAUDE.md](../CLAUDE.md) what is decided.

Only [section 1](#1-what-is-decided) lists decisions. Everything after
it is a proposal for this slice. It is not a decision for the project.
[Section 17](#17-choices-of-this-design) lists the choices that this
design made on its own. [Section 18](#18-open-points) lists what is
open.

**Contents**

- [1. What is decided](#1-what-is-decided)
- [2. Where the system stands](#2-where-the-system-stands)
- [3. What the slice does](#3-what-the-slice-does)
- [4. What it leaves out](#4-what-it-leaves-out)
- [5. What it protects against](#5-what-it-protects-against)
- [6. Users and roles](#6-users-and-roles)
- [7. Signing in](#7-signing-in)
- [8. The second factor](#8-the-second-factor)
- [9. Sessions](#9-sessions)
- [10. Programs that call the API](#10-programs-that-call-the-api)
- [11. Who did what](#11-who-did-what)
- [12. The pages](#12-the-pages)
- [13. On one machine without a sign-in](#13-on-one-machine-without-a-sign-in)
- [14. When another machine reaches the server](#14-when-another-machine-reaches-the-server)
- [15. The API and the parts in their order](#15-the-api-and-the-parts-in-their-order)
- [16. Known limits](#16-known-limits)
- [17. Choices of this design](#17-choices-of-this-design)
- [18. Open points](#18-open-points)

## 1. What is decided

From [CLAUDE.md](../CLAUDE.md), as far as it touches this slice:

- The browser talks to the server alone. The server alone writes to
  PostgreSQL.
- A worker reaches the system through NATS alone.
- No password, token or key goes into a versioned file, a log line or
  a response.
- The client package is the Python client of the HTTP API of the
  server.

Directions given that are not decided:

- The server gets users and a sign-in, later and in the usual way: an
  administration of users, a second factor with a code that changes
  with the time (TOTP) and with passkeys, and OAuth.
- A person has a profile of their own.
- Each user has a text of their own for their agents and can change
  it. That was given on 2026-12-30.
- The API tells roles apart, and each role has rights of its own.
- A missing sign-in is accepted as long as the server is reached from
  its own machine alone.

## 2. Where the system stands

- The server has no sign-in. It listens on the loopback address of
  its machine. A setting can name another address, and nothing warns
  about that.
- It answers under its own names only. It refuses a change and a
  live connection that the page of another site asks for.
- Every program on the machine can use the whole API. It can enter a
  task, allow a command and set the credential of a remote.
- A command in a container was tried on 2026-12-30, with a network,
  against every address of its machine. It did not reach the server.
  That was one set-up, with Docker inside of WSL on Windows.
- What a person does is stored as done by `person`, without a name.
- The server holds a key in a file. It seals the credentials for
  remotes with it.
- The menu of the account on the page has the entries "Your profile"
  and "Sign out". Both say that they come in a later step.

## 3. What the slice does

1. A person signs in with a name and a password.
2. Every path of the API asks for a user.
3. A user can add a second factor: an app that shows codes, or a
   passkey.
4. An administrator makes users, gives them a role and switches them
   off.
5. A person keeps their own page: name, password, second factor,
   sessions and tokens.
6. A program uses the API with a token of a user.
7. What a person does is stored with the user who did it.
8. The server can stand behind a proxy with TLS.
9. A user writes a text for the agents that work for them.

## 4. What it leaves out

- OAuth, in both of its uses. [Section 10](#10-programs-that-call-the-api)
  says how they fit in later.
- Rights for a single project. Every user sees every project.
- A passkey in place of the password.
- Mail. The server sends none, so no user has an address, and nobody
  resets a password by mail.
- The access of a worker to NATS and its encryption. They need a
  design of their own.

## 5. What it protects against

| Who | Today | With this slice |
|---|---|---|
| the page of another site in the same browser | is refused by its origin | is refused by its origin, and its request carries no session |
| a program on the same machine | can do everything | needs a session or a token, unless the sign-in is off |
| someone in the network | does not reach the server | needs a user, and comes through a proxy with TLS |
| a command of an agent in a container | did not reach the server when it was tried | the same, and it would need a token |
| someone with a copy of the database | reads all but the sealed credentials | the same, and finds no password, session or token that works |
| a user with bad intent | | can do what the role allows, and each act names the user |

## 6. Users and roles

A user has a name for the sign-in, a name that is shown, a role and a
state. No mail address is stored. The name for the sign-in has small
letters, digits and hyphens, and it is not changed later. Each user
can change the one that is shown.

| Right | reader | member | administrator |
|---|---|---|---|
| read projects, threads, runs and files | yes | yes | yes |
| enter tasks, write to agents, answer, allow commands, confirm results, change files and notes, decide on the memory | | yes | yes |
| make, change and archive projects, set the credential of a remote, and clear the archives of the memory | | yes | yes |
| the settings for all projects | | | yes |
| users, and the record of sign-ins | | | yes |

- A role holds for the whole server.
- One place in the code answers whether a user may do something. It
  gets the project with the question. So rights for a single project
  can be added without touching the paths.
- The role is read with each request. A change of it counts at once.
- A user who is switched off cannot sign in. Their sessions and
  tokens end, and switching on again brings none of them back.
- An administrator can give another user a new first password. It ends
  the sessions of that user and leaves the second factor. An
  administrator can also end the sessions and the tokens of a user
  alone.
- A user who is removed loses the name, the password, the devices
  and the tokens. What they did stays and names a person who is gone.
- The last administrator can be neither switched off nor removed nor
  given another role.

**The first user** is made on the machine of the server:

```sh
benethos-officina-server users add NAME --role administrator
```

The command prints a password that holds for the first sign-in and for
seven days. After it the person sets one of their own. The same way an
administrator makes users on the page. `benethos-officina-server users reset
NAME` prints a new one and takes the second factor away. It is the last
way in for an administrator who lost everything.

## 7. Signing in

1. The person gives the name and the password. A wrong name and a
   wrong password get the same answer after the same time.
2. A person with a second factor gives it next. Until then the server
   keeps a sign-in that waits. It ends after five minutes or five
   wrong tries and reaches nothing else.
3. The server begins a session.
4. A password that holds once has to be changed before anything else
   opens. After it a second factor is added, when one is asked for.
5. The page opens that the person asked for.

**The password** has at least 15 characters and may have up to 200.
It needs no mix of kinds of characters, and it does not run out after
some time. That follows the guideline of NIST. The length is the one
that it names for a password that is the only factor.

**How it is stored:** with Argon2id, with 64 MiB of memory and two
passes. The library that the server has for sealing brings it. One
check took 74 milliseconds on the machine of the development. The
minimum that OWASP names is 19 MiB. The stored text holds the numbers,
so they can be raised later. At most two checks run at a time, because
of the memory.

**Brakes:** after five wrong tries for one name the next one waits a
minute, and the wait doubles up to 15 minutes. The same counts for one
address after 20. A right sign-in clears the count of the name.

## 8. The second factor

Each user decides on their own whether to have one. When the server is
reached from another machine, an administrator needs one. A setting can
ask it of everyone.

**An app that shows codes** (TOTP). The person scans a picture or types
a text and confirms with the first code. The secret is sealed with the
key that the server has for credentials. Without that key no app can be
added. A code counts once. The one before and the one after the current
code are taken too, for clocks that differ.

**A passkey.** The server stores the public key alone. The device has
to check its user with a PIN, a finger or a face. A passkey belongs to
one address. Browsers make one under a name with HTTPS and under
`localhost`. They make none under an address in numbers, such as
`127.0.0.1`. The page says so and names the address that works.

**Both:**

- A user can have up to ten of each, with names of their own.
- Adding or removing one ends the other sessions of the user.
- As long as a second factor is asked of a user, the last one cannot
  be removed. The new one is added first.
- With the first one come ten recovery codes, shown once. Each
  counts once in place of a second factor. The server stores their
  hashes. The page says how many are left and warns at three. New ones
  can be made at any time and take the place of all old ones. With the
  last second factor the codes go too.
- The page draws the picture for the app from its secret. It asks no
  service for that.
- An administrator can take the second factor of another user away
  and cannot add one.

## 9. Sessions

- A session is a random value of 32 bytes in a cookie. The database
  holds its hash alone.
- A script cannot read the cookie, and the page of another site
  cannot send it. With HTTPS it travels encrypted only.
- A session ends eight hours after its last use, and after 24 hours
  in any case. Both are settings. A page that only follows what
  happens does not count as a use.
- A live connection is opened with the session. The server closes it
  at most a minute after the session ended.
- A request that changes something and comes with a session has to
  name its origin. That is the check of today, and it gets stricter.
- A new password ends the other sessions of the user.
- The person sees the own sessions, with their begin, their last use
  and the browser, and can end each of them.
- A request without a session that counts gets the status 401, and no
  other refusal uses it. The live connection closes with a code of its
  own then. So the page knows when a sign-in is needed. What the role
  does not allow gets 403.

**What outlasts the session** asks for the password again, and for a
second factor when there is one:

- a new password, a second factor that is added or removed, and new
  recovery codes
- a token
- a new user, another role and a new first password for someone else

Such a proof counts for one act and for at most five minutes. So
somebody who took over an open session cannot make a lasting way in
from it.

## 10. Programs that call the API

A user makes a token on their own page, with a name, a role and an end.
The role is at most their own. The end is at most a year away. The page
shows the token once, and the database holds its hash. A token can
outlast the session that made it, so making one asks for the password
again.

- A program sends it in the header `Authorization: Bearer`. A token
  is not taken from an address, since addresses end up in logs.
- The Python client takes a token. A command line tool and an
  extension of an editor use the same way later.
- A token does not reach users, passwords, second factors or other
  tokens.
- It begins with a fixed word, so that a search for secrets finds
  one that was left in a file. The hook of this repository learns
  the word.
- The page shows when a token was last used. A token ends with its
  user.
- A worker needs none. It reaches the system through NATS alone.

**OAuth later.** It has two uses, and each has a place here.

1. A person signs in with the account of another service. That is
   another first step of the same sign-in. The user is tied to the
   account there and has no password here. A ready product for users
   can stand in front of the server in this way.
2. A program gets access for a person without a token that is copied
   by hand. The person agrees on a page of the server. At the end the
   program has a token as above. An editor, a client of MCP or a
   caller of an A2A address would use it.

## 11. Who did what

- Each act of a person is stored with the user: a task, a message, an
  answer, a verdict on a command, a confirmed result, a file, a note,
  a decision on the memory, a change of a project and a credential.
- The page shows the name in place of "a person". For the own acts it
  says "You". What was stored before has no user and reads as today.
- The name of a user does not go to a model. An agent reads that a
  person wrote.
- The server keeps a record: signed in, refused, password changed,
  second factor added or removed, recovery code used, token made or
  removed, user made or changed. Each entry has the time, the user and
  the address. None holds a password, a code or a token. An entry is
  removed after 90 days.
- Administrators read the whole record, every other user the own part.

## 12. The pages

- **Sign in:** the name, the password, then the second factor. While
  no user exists, the page shows the command that makes the first
  one.
- **Your profile:** the shown name, the text for the own agents, the
  password, the second factor, the sessions, the tokens and the own
  part of the record.
- **Users,** for administrators: the list with role, state and last
  sign-in, the form for a new user, and the page of one user.
- **The session ended:** the sign-in lies over the open page and
  hides it, so nobody reads there what stood on it. The same user goes
  on where they were, and a text that was not sent is still there. For
  another user the page begins anew.
- **The sign-in is off:** one page takes the place of the profile and
  the users. It says what that means and how to switch it on.
- The menu of the account gets its two entries. It shows the name and
  the role.
- A control that the role does not allow is not shown. The server
  refuses the request in any case.
- The pages were drawn with made-up data on 2026-12-30, outside of
  the repository.

## 13. On one machine without a sign-in

The setting `OFFICINA_SERVER_SIGN_IN` can be `off`. Then everything is
as today, and a person has no name.

- It can be off only while the server listens on the loopback address
  of its machine. With another address the server says so and does
  not start.
- Without the setting the sign-in is on.
- The file of settings that the set-up for development writes gets the
  value `off`, so trials and tests go on as today.

## 14. When another machine reaches the server

The server speaks no TLS of its own. A proxy in front of it does.

- A setting names the public address, such as
  `https://agents.example.org`. The names that the server answers
  under, the origin of its page, the kind of the cookie and the
  address of the passkeys follow from it.
- A second setting names the proxy. Only from there the server
  believes which address a request came from.
- When the server listens on another address than the loopback one, it
  starts only with a public address. That one has HTTPS or names the
  own machine, such as `http://localhost:8400`. So no password travels
  through a network in plain text.

These points do not belong to this slice. They have to be settled
before a machine from outside reaches the system:

- NATS without encryption, and one access for all workers.
- The credential of a remote in the working copy of an agent.
- The network that some types of agents have for their commands.
- The passwords and keys of the trials. New ones take their place.

## 15. The API and the parts in their order

| Path | What it is for |
|---|---|
| `GET /api/session` | says who is signed in and whether there is a sign-in |
| `POST /api/session`, `/code`, `/passkey` | the two steps of the sign-in |
| `POST /api/session/proof` | the password again, before an act that outlasts the session |
| `DELETE /api/session` | signs out |
| `GET /api/me`, `PATCH` | the own user |
| `PUT /api/me/password` | a new password |
| `/api/me/second-factor`, `/sessions`, `/tokens` | what belongs to the own user |
| `GET /api/users`, `POST`, `PATCH`, `DELETE` | the users, for administrators |
| `POST /api/users/{id}/password` | a new first password for another user |
| `DELETE /api/users/{id}/second-factor` | takes it away from another user |
| `DELETE /api/users/{id}/sessions`, `/tokens` | ends them for another user |
| `GET /api/sign-ins` | the record |

The check for a user stands in front of all paths, in one place. The
paths of the sign-in itself are listed there as open. A test goes
through every path of the application and holds that nothing else
answers without a user.

Each part is of use without the ones behind it:

1. Users, passwords, sessions, the command for the first user, the
   check in front of all paths, the page for the sign-in, and the
   setting that switches it off. Until the third part every user is an
   administrator, and no other role can be given.
2. Who did what.
3. The roles, the page of the users and the record.
4. The app that shows codes, and the recovery codes.
5. Passkeys.
6. Tokens, and the Python client with one.
7. The public address behind a proxy.

## 16. Known limits

- Every user sees every project.
- A member lets agents run commands. The checks for commands hold
  them back, and the role does not.
- Who reads the database reads the work of all projects. Only
  passwords, tokens and credentials are protected there.
- The sign-in protects the API. It does not protect NATS and
  PostgreSQL, which have accesses of their own.
- Whoever tries wrong passwords for a name makes its user wait too,
  for at most 15 minutes. The counts are kept in memory, so a restart
  clears them.
- A new password is not compared with a list of known ones. The
  guideline of NIST asks for that.
- When the file with the key is lost, the apps that show codes no
  longer work. The recovery codes and the passkeys do.
- The record holds addresses and names of persons.
- The clock of the server has to be right for the codes of an app.
- In a container the server listens on all addresses of the container.
  So the sign-in cannot be off there.

## 17. Choices of this design

This design made these choices on its own. Each can be made
differently.

1. The server has the sign-in itself. The other way is a ready product
   for users in front of it. It brings a service of its own with its
   own database, also for one person on one machine. It can come later,
   through OAuth.
2. Three roles for the whole server.
3. The sign-in can be off on the loopback address, and is on without
   a setting.
4. Sessions and tokens are entries in the database and no signed
   texts. So each of them can be ended at once.
5. The numbers: 15 characters, 64 MiB, five tries, eight and 24 hours,
   a year for a token, 90 days for the record. NIST recommends one
   hour without use for a sign-in with two factors. Eight are chosen,
   since a person watches runs that take long.
6. The passkey comes after the password and not in place of it.
7. A user is known by a name and not by a mail address.
8. The name of a user does not go to a model.
9. A token is made by hand and has at most the role of its user.
10. The secret of an app is sealed with the key for credentials, and
    no second key file is needed.
11. The acts that ask for the password again, and that such a proof
    counts once.
12. The page is hidden once its session ended, and not only locked.
13. The picture for the app is drawn on the page. A small library or
    code of its own does that.
14. The codes of an app are checked by the library that the server has
    for sealing. Passkeys need one more. `fido2` needs no other one
    besides, as its page at PyPI said on 2026-12-30.

## 18. Open points

1. Which use of OAuth is meant: a person who signs in with the account
   of another service, a program that gets access, or both.
2. Whether the sign-in can be off on one machine. The proposal is yes.
3. Whether the three roles are enough, or a user gets rights for single
   projects.
4. Whether a second factor is asked of everyone.
5. Which agents work for a user, and so get the text of that user. The
   proposal is those of a run that the user entered, and those of the
   runs that follow from it. Open as well is where the text stands in
   the order type, all projects, project. The proposal is in front of
   the instructions of the project, so that a project counts more.
6. Whether the chats of the eleventh slice are seen by their user
   alone. The proposal is yes.
7. When it is built. The proposal is before anything outside of its
   own machine reaches the server.
8. Whether the rule of section 1 gets an exception. A first password,
   the secret of an app, the recovery codes and a token have to reach
   their person once. The proposal is yes. Each stands in the one
   response that makes it and in none after it, and that response says
   that nothing may store it. In the other way the page makes the four
   itself and only sends them. Then none stands in a response, and the
   server takes over what a browser chose.
