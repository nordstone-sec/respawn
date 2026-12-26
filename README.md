# Respawn

Respawn backs up a Windows computer and helps rebuild it on any hardware after a failure.
It saves your files and also records what the computer is made of: installed programs and selected settings.

> **Status:** early development. The parts below are planned and not ready to use yet.

## Parts

| Folder | What it does | Technology |
|---|---|---|
| `agent/` | Makes regular backups, checks that they can be restored, and records programs and settings | Python, FastAPI, SQLAlchemy |
| `wizard/` | Guides you through restoring programs, settings and data on a new or repaired computer | C#, ASP.NET Core Blazor, EF Core |
| `panel/` | Shows backup status and lets you browse and download backed-up files | Angular |
| `docs/` | Documentation for users and developers | MkDocs |

Backups are stored in a [restic](https://restic.net/) repository. Programs are listed and reinstalled with
[winget](https://learn.microsoft.com/windows/package-manager/winget/).

## How it fits together

1. The agent runs in the background and saves your data together with a *recipe*: a list of programs and copies of settings files.
2. The panel reads the agent's API, so you can check your backups and recover a single file.
3. After a failure, the wizard needs only the backup repository and its password. It does not depend on the agent or the panel.

## License

Released under the [MIT License](LICENSE).
