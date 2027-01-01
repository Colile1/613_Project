# Decision: a locked file instead of user accounts

**Date:** 1 January 2027. **Status:** in use.

## Question

Checks in Check payments are kept in one browser. How can a person continue on another device, with nobody else able to read the work?

## Options

| Option | Works on any device | Who can read the payments | Main problem |
|---|---|---|---|
| Accounts with a hosted database | Yes, by itself | The owner of the database, and anyone who breaks in | Payment data of other people on a server, to secure, delete on request and report on under POPIA |
| Accounts, with data locked on the device first | Yes, by itself | Only the user | The same account system to run, and a forgotten password still loses the work |
| **One file, locked with a password (chosen)** | **Yes, the user moves the file** | **Only someone with the file and the password** | The user has to carry the file |

## Why this one

The app promises that a file of payments never leaves the device, and a test proves it. Accounts would end that promise to solve a problem that a file solves too. There is no server to pay for, and no login between a visitor and the app.

## How it works

- `ui/screening/work.py` writes every check as one text. The page compresses and locks it (`ui/static/js/checks/vault.js`) with encryption that is built into the browser: AES-256-GCM, with a key made from the password by PBKDF2-SHA-256 in 600 000 rounds. The rounds make every guess at the password slow.
- GCM also notices any change to the file, so a damaged or edited file is refused.
- A file may come from anyone. `work.py` therefore rebuilds every value, shortens card numbers again, and refuses the whole file if one part is wrong.
- Opening a file joins the work. A check that is already there is updated, not copied. For each payment the newest decision is kept, and so are the newest limits.

## Consequences

- **A forgotten password cannot be recovered.** The page says so before the file is saved.
- The password is the only protection once a file is shared or stolen, so at least 10 characters are required.
- "Newest" uses the clocks of the two devices. A clock that is wrong can make an older decision win.
- Taking back a decision on one device does not take it back on the other. Joining never removes a decision.
- Only checks are saved. Sessions of the live stream are not: they hold simulated data.

## When to look at accounts again

When real shops use the app regularly and ask for it, or when several people must work on one check.
