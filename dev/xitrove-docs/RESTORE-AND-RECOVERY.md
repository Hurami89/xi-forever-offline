# XITrove M3 — whole-world restore by a separate data folder

How the restore works in `launcher_trove.py` as of 2026-12-01, including the corrections of the independent review of that day. It replaces the in-place restore ("option C"), which is removed: an interrupted `DROP TABLE` can leave a table file that MariaDB never removes, after which a re-import fails for good and repeated attempts can keep MariaDB from starting (incident report of 2026-12-01). For what an operator does when something went wrong, see `OPERATOR-RECOVERY.md`.

## 1. Scope

- Windows only. On another system the restore is refused; nothing of it has been run there.
- The kit's own MariaDB only: the folder `mariadb_dir` of `config.json`, started by the launcher, on this computer, on a fixed local disk. Not a Windows service, not a remote host, not a linked data folder.
- A whole-world restore only. Backups and their manifests are unchanged.
- One launcher folder for one MariaDB folder. Two launcher folders set up for one MariaDB folder is not a supported setup; section 9 says what protects it.
- The game servers are stopped for the whole restore.

## 2. In one paragraph

The backup is read into a **new MariaDB data folder** beside the one in use, by a second MariaDB server on its own port. There it is validated and finalized (new world epoch, audit record), checked, stopped cleanly, started again, checked again, stopped. Only then is the database in use stopped cleanly, and the two folders are exchanged by **two renames**: `data` becomes `data-before-restore-<id>`, and the new folder becomes `data`. MariaDB is started on it, the world is checked once more, and the journal is removed. The folder of before is never written to, never started and never deleted by the restore.

Nothing that changes anything is sent to the database in use: it is read, and it is stopped once.

## 3. Files and folders

In the MariaDB folder (`<id>` = date, time and eight random characters; new for every restore):

| Name | Meaning |
|---|---|
| `data` | The folder MariaDB is started on. The only one the rest of the kit knows |
| `data-new-<id>` | The replacement while it is built and checked |
| `data-before-restore-<id>` | The database as it was before a restore. Kept until the operator removes it |
| `data-failed-<id>` | A replacement that had taken the place of `data` and was taken out again; deleted at the end of the way back |
| `xitrove-restore.guard.json` | The guard: there from before the new folder exists until after the journal is gone |
| `data\xitrove-dir.json` | Marker inside a folder a restore built: which restore, which backup, which epoch, whether the world has XITrove, and the names of all its tables. The folder of before gets no marker |

In the launcher's `backups` folder:

| File | Purpose |
|---|---|
| `db-*.sql` + `.manifest.json` | A backup and its manifest |
| `xitrove-restore.journal` | The journal of an unfinished restore. Format 4 |
| `xitrove-busy.lock` | The lock file; whether the lock is held is decided by the operating system |
| `xitrove-epochs.log`, `xitrove-restores.log` | One line per finished restore; one per removed folder of before |

## 4. Sequence

| Step | Action | Journal | Test hook |
|---|---|---|---|
| S0 | Lock. No journal, no guard of another folder, servers stopped. Supported configuration (section 5). Backup: manifest, SHA-256, made with the servers stopped, of this world. Disk space. From the database in use: version, default character set, settings, the game user's rights, the world's epoch | — | |
| S1 | Guard written, then the journal | `building` | `guard-written`, `journal-written` |
| S2 | New data folder by `mariadb-install-db` (no password on a command line). Second server started on it: 127.0.0.1, a free port chosen by the operating system. The administrator accounts are made the same as those of the database in use: each account's definition as MariaDB writes it down (`SHOW CREATE USER`: every way to log in with its plug-in, the password's hash, lock and expiry) is applied over the connection | `building` | `folder-created`, `second-started` |
| S3 | Game database made with the same default character set; game user and its rights; the backup read in; validated | `building` | `imported`, `validated` |
| S4 | What would be lost, counted against the database in use; the operator confirms | `building` | `confirmed` |
| S5 | Description and kept rows recorded. New epoch and one audit record in one transaction. Full check. Clean stop. The option file of the folder in use copied in. Marker written. Started again; full check; version, character set, settings, the game user and its rights, **the list of all accounts, the administrators' definitions and rights, and the authentication plug-ins with their state** compared with the database in use; the game user logs in. Clean stop | `ready` | `finalized`, `marker-written`, `ready` |
| S6 | **Checked again:** no game server is running, and the guard in the MariaDB folder is still this restore's. If not, nothing is stopped and the restore stays prepared and closed. Then: XITrove setting forced off; the database in use stopped **cleanly**; it is never killed. Right after the stop, a print of its folder is recorded in the journal: every file's name, size and time of last change | `old-stopped` | `rechecked`, `old-stopped` |
| S7a | Journal first, then one rename: `data` → `data-before-restore-<id>` | `swap-1` | `swap-1-intent`, `renamed-1` |
| S7b | Journal first, then one rename: `data-new-<id>` → `data` | `swap-2` | `swap-2-intent`, `renamed-2` |
| S8 | MariaDB started on `data` (by the restore, with the guard's id). Marker, description, epoch, summary, kept rows checked. Logs written. **This check is made every time the step is reached**, also when the journal already says `verified` | `verified` | `started`, `verified`, `logged` |
| S9 | Journal removed, then the guard | — | `journal-removed` |

Until S6 the world in use is untouched and running. A preview (`restore_consequences`) and a cancelled restore end after S4: the new folder is deleted, nothing else happened.

Whatever fails in S2–S5: the second server is stopped (if it does not stop, the restore's own second process is ended), the new folder is deleted, journal and guard are removed. The refusal says "Nothing was changed."

## 5. What is refused before anything is made

A restore begins only when the database is the kit's own and holds nothing a new folder would lack.

| Refusal | Code |
|---|---|
| Not Windows; no MariaDB folder; a remote host; `mariadb_service` set; the data folder is a link; not a fixed local disk | `unsupported` |
| The database in use keeps its data elsewhere than `mariadb_dir\data`; its option file names another data folder | `unsupported` |
| An option file MariaDB would also read (`my.ini`/`my.cnf` in the Windows folder, a drive root or the MariaDB folder) | `unsupported` |
| Any database besides the game's, `mysql`, `sys`, `performance_schema`, `information_schema` and an **empty** `test` | `unsupported` |
| Any account besides `mariadb.sys`, `PUBLIC`, the game user at `localhost` and `127.0.0.1`, and `root` at the four hosts MariaDB's installer makes it for (`localhost`, `127.0.0.1`, `::1`, this computer's name) | `unsupported` |
| A `root` account that does not have exactly the installer's rights (all rights with grant option, the proxy right); any role | `unsupported` |
| A comment on the game database (the new database is made anew and would not have it) | `unsupported` |
| Any right of the game user besides all rights on the game database; rights in `mysql.tables_priv`, `columns_priv`, `procs_priv` | `unsupported` |
| Rows in `mysql.func`, `plugin`, `servers`, `event`; replication; views, routines or events in the game database | `unsupported` |
| A folder of an earlier restore beside `data` (also the folder of before) | `previous` |
| A guard that is not this launcher folder's | `marked` |
| A journal | `restore` |
| Game servers running | `running` |
| Backup or manifest missing, damaged, of another world, made while the servers ran | `backup` |
| Not enough free disk space, or it cannot be read; the database cannot be read | `check` |
| Not the kit's database at all (no administrator password) | `no-root` |

A world with XITrove items or history is never put back by the old plain import: `restore_dump` sends it to this restore, and a refusal here is the answer.

## 6. The gate: nothing starts during a restore

1. `launcher_setup.start_mariadb` and `init_mariadb` — the only functions that start MariaDB or create a data folder — refuse while the guard exists, unless the restore itself calls them with the guard's id. Both also refuse whenever `data` is missing and a folder of a restore lies beside it, guard or no guard: a missing `data` beside such a folder is never a new installation.
2. `launcher_trove.gate_before_database` is asked by PLAY before the database is started. It reads files only: the lock, the journal, the guard, the folders.
3. `launcher_trove.start_gate` (after the database is up) asks the same again, then does XITrove's own preflight.

While a journal or a foreign guard exists: no backup, no character replacement, no unlock, no second restore.

Those operations ask the database where it keeps its data and look for a guard there. If the database does not answer that question, or the folder cannot be looked at, the operation is refused (`check`): a check that was not made is not a passed check. A database whose data folder this computer cannot see (another computer): the guard cannot be looked for there. If that database has XITrove's tables, the operation is refused (`check`). Only a database without any XITrove table — an installation that does not use XITrove — is let through, so that the kit's backups and character functions for such an installation stay as they were. A whole-world restore of a database on another computer is not supported in any case.

## 7. Continuing an interrupted restore

What is on disk decides; the journal supplies the id, the names and the direction. A rename is made only if its source exists and its target does not. `D` = `data`, `N` = the new folder, `B` = the folder of before, `F` = a withdrawn folder.

| On disk | Journal | Finish (`recover`) | Go back (`rollback`) |
|---|---|---|---|
| D | `building` | Journal and guard removed; nothing was restored | The same |
| D + N | `building` | **Not continued:** N deleted, journal and guard removed | The same |
| D + N | `ready`, `old-stopped`, `swap-1` | Continue at S6 | N deleted, journal and guard removed |
| B + N, no D | `swap-1`, `swap-2` | Rename N → D, continue at S8 | Rename B → D, N deleted |
| D (with this restore's marker) + B | `swap-2` | Continue at S8 | MariaDB stopped cleanly, D → F, B → D, F deleted |
| D (marker) + B | `verified` | The world is checked again (S8); only if it passes are journal and guard removed | As in the row above |
| F + B, no D | going back | Rename B → D, F deleted | The same |
| D (no marker) + F or N | going back | F and N deleted, journal and guard removed | The same |
| Anything else | any | Refused (`mixed`); nothing is touched; everything stays closed | The same |

- A way back once begun is kept: `recover` then continues backwards.
- The way back puts the folder of before in place only if it can be established as the one that was stopped: there under exactly its name, a real folder, not the folder this restore built, and giving the same print as when it was stopped. Otherwise nothing is renamed (`mixed`). It is taken only while no game server runs.
- From `verified` the way back is possible under the same conditions: the journal still exists, so the launcher has started nothing on the restored world. Once the journal is gone there is none.
- A folder that was being built is never continued. Continuing would send statements again to a folder in which something failed.
- A rename that Windows refuses (a program holds a file in the folder; nothing is moved then) is tried again for 30 seconds, then the restore stops where it is, closed. It is never replaced by copying.
- A journal whose folder names are not exactly the ones its id gives is unusable (`mixed`). A journal is acted on only for the MariaDB folder and database name it was written for, and only if that folder carries its guard (`identity`).
- Deleting N or F is deleting files in a folder that will not be started again.

## 8. A database that does not start

`restore_world(unstartable=True)`, reached only by `python launcher_trove.py restore-unstartable <backup.sql>`. It is not entered by PLAY, by the launcher's windows, by the updater or by any automatic path.

What it establishes from files, because the database cannot be asked:

- nothing answers on the database's port, and the database's own log shows a last start that did not reach "ready for connections";
- the data folder holds the game database's folder with readable settings, and no database besides it, the system ones and an empty `test`;
- the backup has a manifest, is named for this database, and is of the same world as the newest backup in this launcher's `backups` folder.

If any of these cannot be established, it is refused. What it cannot establish is said before the confirmation, and the confirmation is required: accounts and rights beyond the game's own are not carried over and could not be checked; what the lost world held beyond the backup could not be counted; its settings could not be compared.

The sequence is the same from S1 on, without S4's count and without stopping anything at S6. The folder of before is kept unchanged like any other.

## 9. Two launcher folders on one MariaDB folder

Not supported. The guard lies in the MariaDB folder, so a second launcher folder that uses it sees an unfinished restore of the first: it starts nothing, makes no backup, begins no restore, replaces no character. Before the guard is written there is no coordination between two folders.

## 10. After a restore

- `data-before-restore-<id>` stays. The launcher never deletes it. `python launcher_trove.py discard-previous` lists it; `discard-previous <name>` removes it, refusing anything that is not exactly such a folder of this MariaDB folder, a folder a database runs on, a folder a program holds a file of, and any time a restore is unfinished or running.
- It is removed **only when the database in use is established as the restored world**, because it may otherwise be the only copy of the world: `data` must exist and carry the marker of the restore that set that folder aside; MariaDB must be running and say that it runs on `data`; the game database must hold **every table the restored world had** (the restore records the list in the marker: character tables, XITrove's warehouse tables if that world had them, everything else - except, since 2026-12-19, the server's game data an update dropped: a table with a file in the server's `sql` folder that is not a player table, or one a `tools/migrations` file drops; a world from before XITrove has no warehouse tables in its list; tables added since are no objection; contents are not compared), with none that cannot be opened; and its world epoch must be the one that restore gave it. A marker without such a list (a restore made by an earlier development version) establishes nothing, and the command refuses. All of this is checked under the launcher's lock. **The database must already be running: the command never starts, creates or repairs one.** If `data` is missing, empty, not that restore's folder, not running or not readable, the command refuses and removes nothing.
- A new restore is refused (`previous`) while it exists.
- (2026-12-19) The launcher's button, CHARACTERS > Whole database > **Restore a backup...**: the player picks a backup file (`backups\db-*.sql`, Windows' own file picker) and answers Restore or Cancel, with "Back up my current world first" ticked by default. Then `restore_backup_file`, under one hold of the busy lock: the backup of now (`db-before-restore-<time>.sql`, never deleted by this), the removal of a folder of before an earlier restore kept, `restore_world` (the player's Restore is its confirmation), and the removal of the folder of before this restore kept - the player's backup is the way back, so such folders do not pile up. A refusal is shown in `restore_world`'s own words. "Back up database now" refuses while the game runs, since such a backup could never be restored.
- (2026-12-29) **A backup of another installation** (typically from before a full reinstall: a new database has a new world id). The button asks a second time, with what it means; `restore_backup_file(other_world=True)` is that yes, and the command line has no such option. Accepted only when the world in use has no Trove items or history and the backup is not known to be of a newer version (`versions.server` in the manifest, written since then). The world of now is then always saved first. In the new folder, before anything is exchanged: the installed version's database update runs (`launcher_update.update_database`; an SQL error in a file, or a migration still to do after it, is a failure), no character, item, mail, sale or Trove record may be lost or different after it (the server's own update may ADD a mail and character variables), and this installation's logins (main, second window, GM) get its passwords. A main login the backup does not have: the backup's one player account takes it, with its Trove; when there are several, or that login has no characters while another has, code `login`. The launcher does not close meanwhile. Not covered: the world copies `backups\world\*.sql.gz`, which carry no manifest. Anything wrong: the new folder goes, the world in use was not touched. The restore log and the marker in the data folder record both world ids and the checksum of the backup of now, and exactly that backup is accepted again as the way back. Another backup from before the reinstall has the id of the world in use by then: nothing is asked, but it is updated and checked in the same way.
- The way back (`rollback`) exists as long as the journal does, that is until the restore is complete. After that the launcher offers none: the restored world may have been played. `OPERATOR-RECOVERY.md` says what a manual return means.

## 11. Refusal codes of the restore

`backup`, `busy`, `cancelled`, `check`, `failed` (the new folder could not be prepared; nothing changed), `identity`, `interrupted` (stopped after `ready`; the journal is kept), `login` and `other-world` (a backup of another installation, section 10), `marked`, `mixed`, `no-root`, `previous`, `restore`, `running`, `unsupported`.

## 12. Limits

1. A power loss was not tested. Process ends were: of the launcher between the renames, of the second server during its import. Whether a rename is on disk at the moment of a power loss is the file system's matter.
2. Windows only; Linux untested and refused.
3. One launcher folder per MariaDB folder.
4. Time and disk use on a large world are not measured. A new data folder is about 145 MB before any data; the folder of before stays until removed.
5. If the database in use does not stop cleanly at S6, the restore stops with its new folder ready (`ready`); it is never killed. The operator finishes or goes back.
6. A MariaDB that hangs when it is started on the new `data` at S8 keeps its files held; the way back then needs that process ended by the operator first.
7. Accounts, rights, roles, databases or a database comment the kit did not make are a refusal, not carried over. An administrator account made for this computer under an earlier computer name is such an account.
8. Nothing here has been run through the launcher's windows or followed by a game session.
9. The updater and the old plain import (for worlds without XITrove history) still send drops and creates to the database in use. They are outside this restore and under separate review.
