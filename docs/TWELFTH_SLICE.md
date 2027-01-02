# The twelfth slice

Written 2026-12-30 and changed on the same day. This file is the design
of the twelfth slice of Officina: users, the sign-in and the profile of
a person. It is built. The sign-in is required, and no setting takes
that away. [IDEAS.md](IDEAS.md) holds the ideas of the project, and
[DECISIONS.md](DECISIONS.md) what is decided.

Only [section 1](#1-what-is-decided) lists decisions. Everything after
it is a proposal for this slice. It is not a decision for the project.
[Section 16](#16-choices-of-this-design) lists the choices that this
design made on its own. [Section 17](#17-open-points) lists what is
open.

**Contents**

- [1. What is decided](#1-what-is-decided)
- [2. Where the system stands](#2-where-the-system-stands)
- [3. What the slice does](#3-what-the-slice-does)
- [4. What it leaves out](#4-what-it-leaves-out)
- [5. What it protects against](#5-what-it-protects-against)
- [6. Users](#6-users)
- [7. Signing in](#7-signing-in)
- [8. The second factor](#8-the-second-factor)
- [9. Sessions](#9-sessions)
- [10. Programs that call the API](#10-programs-that-call-the-api)
- [11. Who did what](#11-who-did-what)
- [12. The pages](#12-the-pages)
- [13. When another machine reaches the server](#13-when-another-machine-reaches-the-server)
- [14. The API and the parts in their order](#14-the-api-and-the-parts-in-their-order)
- [15. Known limits](#15-known-limits)
- [16. Choices of this design](#16-choices-of-this-design)
- [17. Open points](#17-open-points)

## 1. What is decided

From [DECISIONS.md](DECISIONS.md), as far as it touches this slice:

- The browser talks to the server alone. The server alone writes to
  PostgreSQL.
- A worker reaches the system through NATS alone.
- No password, token or key goes into a versioned file, a log line or
  a response. The one exception: the response that makes a secret for
  a person shows it once. Decided on 2026-12-30.
- A user can store a text for the own agents. The agents of the runs
  that this user started get it, before the instructions of the
  project. Decided on 2026-12-31.
- The client package is the Python client of the HTTP API of the
  server.

Directions given that are not decided:

- The server gets users and a sign-in, later and in the usual way: an
  administration of users, a second factor with a code that changes
  with the time (TOTP) and with passkeys, and OAuth.
- A person has a profile of their own.
- Each user has a text of their own for their agents and can change
  it. That was given on 2026-12-30 and decided on 2026-12-31, as
  above.
- The API tells roles apart, and each role has rights of its own.
  Since 2026-12-30 no large set of roles and rights is expected. What
  is needed of them is looked at later.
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
2. Every path of the API asks for a user, also on a machine that
   nobody else reaches.
3. A user can add a second factor: an app that shows codes, or a
   passkey.
4. An administrator makes users and switches them off.
5. A person keeps their own page: password, second factor, sessions,
   tokens and the text for their agents.
6. A program uses the API with a token of a user.
7. What a person does is stored with the user who did it.
8. The server can stand behind a proxy with TLS.

## 4. What it leaves out

- Roles, beyond administrator and user, and rights for a single
  project. Every user sees every project and can work in it. A chat is
  seen by the user who began it alone.
- OAuth. [Section 10](#10-programs-that-call-the-api) says how it fits
  in later.
- A passkey in place of the password.
- A setting that asks everyone for a second factor.
- A user for a program. A token belongs to the user of a person.
- Mail. The server sends none, so no user has an address, and nobody
  resets a password by mail.
- The access of a worker to NATS and its encryption. They need a
  design of their own.

## 5. What it protects against

| Who | Today | With this slice |
|---|---|---|
| the page of another site in the same browser | is refused by its origin | is refused by its origin, and its request carries no session |
| a program on the same machine | can do everything | needs a session or a token |
| someone in the network | does not reach the server | needs a user, and comes through a proxy with TLS |
| a command of an agent in a container | did not reach the server when it was tried | the same, and it would need a token |
| someone with a copy of the database | reads all but the sealed credentials | the same, and finds no password, session, code or token that works |
| a user with bad intent | | can do what every user can, and each act names the user |

## 6. Users

A user has a name, a password and a state: active or switched off.
Each user has one role: administrator or user. There are no others.

| May | every user | administrator |
|---|---|---|
| see and do everything in the projects, allowing commands included | yes | yes |
| hand over a project that the user owns | yes | yes |
| keep the own page | yes | yes |
| manage the users and read the record of all sign-ins | | yes |
| change the settings for all projects | | yes |

- One place in the code answers whether a user may do something. It is
  told the user, the act and the project. So further roles, or rights
  for a single project, can be added there without touching the paths.
- The role is read with each request. A change of it counts at once.
- **The name** serves for the sign-in, and the page shows it. It has up
  to 60 characters. Upper and lower case make no second name, and
  neither does another way to store the same accent. An administrator
  can change it.
- **A new user** gets a one-time password. The administrator sees it
  once and hands it on. It holds for one sign-in and for seven days.
- An administrator can give another user a new one-time password. It
  ends the sessions and the tokens of that user and leaves the second
  factor. The command below does the same. A user who is switched off
  gets none.
- An administrator can take away the second factor of another user.
  That ends the sessions and the tokens too, and so does the command.
- These acts are the way back in after somebody else got hold of a
  user. A token that they made would go on for up to a year otherwise.
  A user who changes the own password keeps the tokens, and sees and
  removes them on the same page.
- An administrator can also end the sessions of another user, or the
  tokens, and leave the rest.
- A user who is switched off cannot sign in. Their sessions and
  tokens end, and switching on again brings none of them back. What
  works or waits in the chats of that user is stopped in the same
  step.
- A user who is removed loses the name, the password, the devices
  and the tokens. What they did stays and names a person who is gone.
  What works or waits in the chats of that user is stopped in the same
  step.
- Since 2027-01-02 each project belongs to one user, who entered it or
  got it from the owner before. The owner hands it over to another
  active user. The credential for its remote is removed then. A program
  with a token does not hand a project over.
- An administrator who removes a user with projects names one active
  user who gets all of them. A user who is switched off keeps them.
- Each user sees the names of the active users, to choose one of them.
- Nobody switches off or removes the own user, or changes its role.
  The server also holds that one administrator is left when two of
  them change each other at the same time.

**On the machine of the server** there are three commands:

```sh
benethos-officina-server users create-admin NAME
benethos-officina-server users set-password NAME
benethos-officina-server users reset-second-factor NAME
```

The first one makes the first user. It and the second one print a
one-time password, and nothing else goes to the standard output. The
last two are the way back in for an administrator who lost everything.

## 7. Signing in

1. The person gives the name and the password. A wrong name and a
   wrong password get the same answer after the same time.
2. A person with a second factor gives it next. Until then the server
   keeps a sign-in that waits. It ends after five minutes or five
   wrong tries and reaches nothing else.
3. The server begins a session.
4. A one-time password has to be changed before anything else opens.
   The second factor comes before that. So whoever holds a one-time
   password alone cannot take over a user who has one.
5. The page opens that the person asked for.

**The password** has at least 15 characters and may have up to 256.
It needs no mix of kinds of characters, and it does not run out after
some time. That follows the guideline of NIST. The length is the one
that it names for a password that is the only factor.

**How it is stored:** with Argon2id, with 64 MiB of memory and two
passes. The library that the server has for sealing brings it. One
check took 74 milliseconds on the machine of the development. The
minimum that OWASP names is 19 MiB. The other common way, scrypt from
the standard library, took more than ten times as long there with half
of the memory. The stored text holds the numbers, so they can be raised
later. At most two checks run at a time, because of the memory. At most
60 are at work or wait for it, from all addresses together. The next
one is told to come back in five seconds, and that is no wrong try. So
the last of them waits for about three seconds.

**Brakes:** a right sign-in does not clear the wrong tries before it.
Whoever has a user could otherwise guess the password of another one
without an end.

- Ten wrong tries from one address within 15 minutes close the sign-in
  for that address, for 15 minutes.
- Ten wrong tokens from one address within 15 minutes close that
  address for further wrong ones, for 15 minutes. A right one passes.
  They are counted apart from the wrong passwords.
- Ten wrong tries for one name within 15 minutes, from any address,
  make that name wait for a minute.
- After five wrong codes of an app the server takes none for that user
  for a minute. After each five more the wait is twice as long, up to a
  day. A right sign-in does not shorten it, since whoever tries codes
  knows the password already. A passkey and a recovery code work
  meanwhile. The count goes back by five for each day without a wrong
  code, and a new password of the user ends it.

## 8. The second factor

Each user decides on their own whether to have one.

**An app that shows codes** (TOTP). The person scans a picture or types
a text and confirms with the first code, within 15 minutes. The secret
is stored with the first right code and not before. It is sealed with
the key that the server has for credentials. A code counts once. The
one before and the one after the current code are taken too, for clocks
that differ.

**A passkey.** The server stores the public key alone. The device has
to check its user with a PIN, a finger or a face. An answer of the
device counts once, and only from the own page of the server. A counter
that did not grow is refused, since it shows a copy of the key. A
passkey belongs to one address. Browsers make one under a name with
HTTPS and under `localhost`. They make none under an address in
numbers, such as `127.0.0.1`. The page says so and names the address
that works.

**Both:**

- A user can have up to ten of each, with names of their own. Every
  passkey is stored once in the whole server.
- Adding or removing one ends the other sessions of the user.
- With the first one come ten recovery codes of fifteen characters,
  shown once. Each counts once in place of a second factor. The page
  says how many are left. New ones can be made at any time and take the
  place of all old ones. With the last device the codes go too.
- The server stores a hash of each recovery code that needs a key. The
  key is made from the one for credentials. So a copy of the database
  alone is not enough to try a guess.
- Without the key for credentials no second factor can be added. The
  page says so.
- The server draws the picture for the app from the secret. It asks no
  service for that.
- An administrator can take the second factor of another user away
  and cannot add one. That ends the sessions and the tokens of the
  user.

## 9. Sessions

- A session is a random value of 32 bytes in a cookie. The database
  holds its hash alone.
- A script cannot read the cookie, and the page of another site
  cannot send it. With HTTPS it travels encrypted only, and its name
  begins with `__Host-`. So the server of a neighbouring name cannot
  set one.
- A session ends eight hours after its last use, and after 24 hours
  in any case. Both are settings. A page that only follows what
  happens does not count as a use.
- A user has at most ten sessions. A new one ends the one whose last
  use is the longest ago.
- A live connection is opened with the session. The server closes it
  at most a minute after the session ended.
- A request that changes something and comes with a session has to
  name its origin. That is the check of today, and it gets stricter.
- A new password ends the other sessions of the user.
- The person sees the own sessions, with their start, their last use
  and the browser, and can end each of them.
- A request without a session that counts gets the status 401, and no
  other refusal uses it. The live connection closes with a code of its
  own then. So the page knows when a sign-in is needed. What a user may
  not do gets 403.

**What outlasts the session** asks for the password again, and for a
second factor when there is one:

- a new password, a second factor that is added or removed, and new
  recovery codes
- a token
- a new user, another role, a one-time password for someone else and
  taking a second factor from them
- switching a user on, and a new name of any user, since the name is a
  part of the sign-in
- removing a user, since nothing brings one back

So what opens a way in or changes one asks for it. What only closes one
does not: switching off, ending the sessions and ending the tokens.

The request that does it carries both, and they count for that request
alone. So somebody who took over an open session cannot make a lasting
way in from it.

## 10. Programs that call the API

A user makes a token on their own page, with a name and an end. The end
is at most a year away. The page shows the token once, and the database
holds its hash.

- A program sends it in the header `Authorization: Bearer`. A token
  is not taken from an address, since addresses end up in logs.
- It may do what its user may. It does not reach users, passwords,
  second factors or other tokens. It reads the settings for all
  projects and does not change them.
- The Python client takes a token. A command line tool and an
  extension of an editor use the same way later.
- It begins with a fixed word, so that a search for secrets finds
  one that was left in a file. The hook of this repository learns
  the word.
- The page shows when a token was last used. A token ends with its
  user.
- A user has at most 50 tokens that have not ended. One that ended is
  listed for 30 days more.
- A worker needs none. It reaches the system through NATS alone.
- A test or a trial signs in like everyone else. Its script makes a
  user with the command and goes on through the API.

**OAuth later.** It lets a program in for a person without a token that
is copied by hand, such as an editor, a client of MCP or a caller of an
A2A address. An authorization server beside this one does the protocol.
The person still signs in here, agrees on a page of this server and
sees and ends what a program got.

OAuth can also let a person sign in with the account of another
service. That would be another first step of the same sign-in. It is not
planned here.

## 11. Who did what

- Each act of a person is stored with the user: a task, a message, an
  answer, a verdict on a command, a confirmed result, a file, a note,
  a decision on the memory, a change of a project and a credential.
- The user is stored by the id, and the name is looked up when it is
  read. A removed user leaves the id behind and no name.
- No request says who acts. The session or the token does. What a
  program does with a token counts as done by its user.
- What a person changes in a project itself has a list of its own:
  entered, changed, archived, the links and folders, the credential, a
  removed file, a cleared archive, a repository that was packed. It
  names what was changed and holds no value. Since 2027-01-01 a
  project names no folder of a worker, so the list holds none. Since
  2027-01-02 it says as well who handed the project over, and to whom.
- Two acts leave no trace: another title for a chat, and letting a line
  of runs go on.
- A file that waits for its text can be used and removed by the user
  who sent it, and by nobody else. Nobody else reads it either.
- The page shows the name in place of "a person". For the own acts it
  says "You". What was stored before has no user and reads as today.
- The name of a user does not go to a model. An agent reads that a
  person wrote.
- The server keeps a record: signed in, refused, password changed,
  second factor added or removed, recovery code used, token made or
  removed, user made or changed. Each entry has the time, the user and
  the address. None holds a password, a code or a token. An entry is
  removed after 90 days. Of what was refused for one user it takes 20
  entries in an hour, and as many for all names that nobody has. The
  further ones are left out, so that an attack does not fill the table.
  A wrong token is not in the record. A name that
  nobody has is not repeated there, since somebody can have typed a
  password into the wrong field.
- Administrators read the whole record, every other user the own part.

## 12. The pages

- **Sign in:** the name, the password, then the second factor. After a
  password it offers one way and lists the others. While no user
  exists, the page shows the command that makes the first one.
- **Your profile:** the name, the text for the own agents, the
  password, the second factor, the sessions, the tokens and the own
  part of the record.
- **Users,** for administrators: the list with state and last sign-in,
  the form for a new user, and the page of one user.
- **The session ended:** the sign-in lies over the open page and
  hides it, so nobody reads there what stood on it. The same user goes
  on where they were, and a text that was not sent is still there. For
  another user the page starts anew.
- The menu of the account gets its two entries and shows the name.
- What a user may not do is not shown. The server refuses the request
  in any case.
- The pages were drawn with made-up data on 2026-12-30, outside of
  the repository. The drawing still has three roles and a way to
  switch the sign-in off.

## 13. When another machine reaches the server

The server speaks no TLS of its own. A proxy in front of it does.

- A setting names the public address, such as
  `https://agents.example.org`. The names that the server answers
  under, the origin of its page, the kind of the cookie and the
  address of the passkeys follow from it. With an address that has
  HTTPS the browser sends the cookie over HTTPS alone. The names of the
  own machine go on beside it, without that.
- The proxy passes on the name that the browser asked for. The server
  does not look for it in another header.
- A second setting names the proxy. Only from there the server
  believes which address a request came from. Without it every visitor
  counts as the proxy, and the brakes of section 7 hit all at once.
- When the server listens on another address than the loopback one, it
  starts only with a public address. That one has HTTPS or names the
  own machine, such as `http://localhost:8400`. So no password travels
  through a network in plain text.
- The server cannot see whether somebody goes around the proxy. The
  network has to keep everybody else away from its port.

These points do not belong to this slice. They have to be settled
before a machine from outside reaches the system:

- NATS without encryption, and one access for all workers.
- The credential of a remote in the working copy of an agent.
- The network that some types of agents have for their commands.
- The passwords and keys of the trials. New ones take their place.

## 14. The API and the parts in their order

| Path | What it is for |
|---|---|
| `GET /api/session` | says who is signed in |
| `POST /api/session` | the name and the password |
| `POST /api/session/second-factor` | the second step: a code, a passkey or a recovery code |
| `POST /api/session/second-factor/passkey` | what a passkey answers to |
| `DELETE /api/session` | signs out |
| `GET /api/me`, `PATCH` | the own user with the text for the own agents |
| `PUT /api/me/password` | a new password |
| `/api/me/second-factor`, `/sessions`, `/tokens` | what belongs to the own user |
| `GET /api/users`, `POST`, `PATCH`, `DELETE` | the users, for administrators |
| `POST /api/users/{id}/password` | a one-time password for another user |
| `DELETE /api/users/{id}/second-factor` | takes it away from another user |
| `DELETE /api/users/{id}/sessions`, `/tokens` | ends them for another user |
| `GET /api/sign-ins` | the record |
| `GET /api/projects/{id}/changes` | who changed what in a project |

The check for a user stands in front of all paths, in one place. The
paths of the sign-in itself are listed there as open. A test goes
through every path of the application and holds that nothing else
answers without a user. Another test holds a list of all paths that
says for each whether a token reaches it. A new path fails it until
that was decided.

1. Users, passwords, sessions, the brakes, the three commands, the
   check in front of all paths, and the page for the sign-in. Until the
   fourth part each user is made with the command and is an
   administrator.
2. Tokens, and the Python client with one. This part goes into use
   together with the first. Without it every program is locked out.
3. Who did what.
4. The page of the users, their role, and the record.
5. The profile: the password, the sessions and the text for the own
   agents.
6. The app that shows codes, and the recovery codes.
7. Passkeys.
8. The public address behind a proxy.

The second factor is of use as soon as others reach the server. So the
parts 6 to 8 can come later than the ones before them.

## 15. Known limits

- Every user sees every project and can let agents run commands. The
  checks for commands hold agents back, and no right holds a user back.
- A chat from the time before the users is seen by nobody, and neither
  is one of a user who was removed. Both stay in the database.
- Who reads the database reads the work of all projects and all chats. Only
  passwords, codes, tokens and credentials are protected there.
- The sign-in protects the API. It does not protect NATS and
  PostgreSQL, which have accesses of their own.
- Whoever tries wrong passwords for a name makes its user wait too, for
  a minute at a time.
- The counts of the brakes are kept in memory. A restart clears them.
- The brake for an address takes the one of the connection. What a
  header says about it is believed from the proxy of section 13 alone.
  Behind a proxy that no setting names, ten wrong tries of one person
  close the sign-in for everybody.
- That brake counts each IPv6 address apart. One machine can have very
  many of them. It matters once the server listens on such an address.
- Tries from many addresses at the same time can take all 60 places
  for a check. Real sign-ins are told to come back meanwhile.
- When the numbers of the hash are raised, a name with an old hash
  answers faster than a name that nobody has, until its user chose a
  new password.
- Both brakes, for passwords and for tokens, go by the address. All
  browsers of one machine share one, and so do all behind one router.
  Ten wrong passwords there close the sign-in for each of them. A
  right token is never held up.
- Two names that look alike and use letters of two scripts are two
  names. An administrator makes every user.
- A browser sends the cookie to every port of the machine. So another
  program that serves pages there under the same name can read it.
- A new password is not compared with a list of known ones. The
  guideline of NIST asks for that.
- When the file with the key is lost, the apps and the recovery codes
  no longer work. The passkeys do. The command takes the second factor
  away.
- The record holds addresses and names of persons.
- The clock of the server has to be right for the codes of an app.
- The server slows down wrong tries and no other requests.

## 16. Choices of this design

This design made these choices on its own. Each can be made
differently.

1. The server has the sign-in itself. The other way is a ready product
   for users in front of it. It brings a service of its own with its
   own database, also for one person on one machine.
2. Two roles alone, administrator and user. With a single one every
   user could give another one a new password and act under that name.
3. No switch turns the sign-in off, also not on one machine. So every
   act has a name, and there is one way to build, to test and to
   describe.
4. Sessions and tokens are entries in the database. Each of them can be
   ended at once, and a restart of the server signs nobody out.
5. The numbers: 15 characters, 64 MiB, ten tries, eight and 24 hours,
   seven days for a one-time password, a year for a token, 90 days for
   the record. NIST recommends one hour without use for a sign-in with
   two factors. Eight are chosen, since a person watches runs that take
   long.
6. The passkey comes after the password and not in place of it.
7. One name for the sign-in and for the page, and no mail address.
8. The name of a user does not go to a model.
9. A token is made by hand and has an end.
10. The key for credentials protects the second factor too. No second
    key file is needed.
11. The acts that ask for the password again.
12. The page is hidden once its session ended, and not only locked.
13. The server draws the picture for the app, with the library `segno`.
    It needs no other one besides.
14. The codes of an app are checked by the library that the server has
    for sealing. Passkeys need one more. `fido2` needs no other one
    besides, as its page at PyPI said on 2026-12-30.

## 17. Open points

1. Whether the rule of section 1 gets an exception. Decided on
   2026-12-30: the response that makes a secret for a person shows it
   once.
2. When it is built. The slice is built.
3. Whether more than the two roles are needed.
4. Which agents work for a user, and so get the text of that user.
   Decided on 2026-12-31: those of the runs that this user started.
   The text stands before the instructions of the project.
5. Whether the chats of the eleventh slice are seen by their user
   alone. Decided on 2026-12-31: a user sees the own chats alone. An
   administrator sees no more than others.
6. Whether a second factor is asked of everyone once other machines
   reach the server. The proposal is no, with a setting for it when it
   is wanted.
