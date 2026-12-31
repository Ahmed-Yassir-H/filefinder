# Technical decisions

A short record of the main choices and their reasons.

## 1. A local web server inside a desktop window

FastAPI does the work and React draws the interface. pywebview shows it in the web view already built into Windows and macOS, so the app does not need to include a whole browser.

**Trade-off:** the two systems use different browser engines, so both need testing.

## 2. Three checks on every API request

Listening on `127.0.0.1` is not enough, because a website open in a browser can still send requests to it. The server also checks the Host header, the Origin header and a random token made at each launch.

The token reaches the page in the part of the address after `#`, which browsers do not send to servers.

**Limit:** this does not protect against harmful software already running under the same user account.

## 3. Permissive licences

FileFinder uses the MIT licence. PyMuPDF was not chosen for reading PDFs because its AGPL licence adds obligations.

## 4. Automatic checks

Linux checks run on every push. Windows and Mac checks run on milestone tags, because they use more of GitHub's free allowance.
