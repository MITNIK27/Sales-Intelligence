# Sales Intelligence front end: install on Windows Server (IIS)

The web pages people open, at **https://salesintelligence.creatingwow.in**. Static files only: no
Node.js, no Python. It calls the API at **https://salesintelligenceapi.creatingwow.in** (fixed when this
package was built; see `VERSION.txt`).

## What the server needs (IT, once)
- IIS with the **URL Rewrite** module (Microsoft download).
- An HTTPS certificate for `salesintelligence.creatingwow.in` (or a wildcard for `*.creatingwow.in`) in
  the machine's certificate store (LocalMachine\My). Note its thumbprint.
- DNS: `salesintelligence.creatingwow.in` pointing to this server (144.79.8.190).
- Inbound port 443 open to the people who will use it.

If IIS is not installed yet:

```powershell
Install-WindowsFeature Web-Server, Web-Static-Content, Web-Default-Doc, Web-Http-Errors, Web-Filtering, Web-Mgmt-Console
```

## Install, and every later update

Copy this whole folder to the server, then in an **elevated PowerShell** in this folder:

```powershell
Set-ExecutionPolicy -Scope Process Bypass
.\install-frontend.ps1 -CertThumbprint <certificate-thumbprint>
```

It copies `site\` to `C:\inetpub\sales-intelligence`, creates the IIS site `SalesIntelligence` with an
HTTPS binding for the hostname, and checks that the page answers. Options: `-HostName`, `-SitePath`,
`-SiteName`.

## After the first install (Sales Intelligence team)
Add `salesintelligence.creatingwow.in` to the authorized domains of our Firebase project
(Authentication, Settings), otherwise Google sign-in is refused.

## If something is wrong
| Symptom | Check |
|---|---|
| Refreshing a page gives 404 | URL Rewrite is not installed, or `web.config` is missing from the site folder |
| The page loads but says the server is offline | The back end is not running, or its `CORS_ALLOWED_ORIGINS` does not list `https://salesintelligence.creatingwow.in` |
| Google sign-in refused | The hostname is not in Firebase's authorized domains |
