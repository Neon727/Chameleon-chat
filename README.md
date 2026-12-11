# Chameleon Chat (Archived)

> **Note**: This repository is archived and no longer maintained. It is preserved here as a time capsule of early software engineering experiments.

Chameleon Chat is a peer-to-peer LAN chat application built entirely in Python using raw TCP sockets. It was built long before I knew what REST APIs, WebSockets, or proper encryption were.

### 🛠️ How it worked
*   **The Lobby**: It used a GitHub Gist as a free, public database to store room names and IP addresses. Hosting a room would update the Gist with your public IP, and joining a room would fetch it.
*   **The Connection**: It used `miniupnpc` to automatically open a port on your router via UPnP, then listened for raw TCP connections using a hardcoded handshake string.
*   **Voice Chat**: It captured raw audio via `sounddevice`, converted it to numpy arrays, and blasted it over the TCP socket to other clients.
*   **Security**: None. It was completely unencrypted.

### 💡 What I learned from this project
This project was a masterclass in low-level networking. I learned how TCP handshakes work, how to broadcast data to multiple clients, how to handle file transfers over raw sockets, and how to NAT-traverse a home router.

It is a far cry from the production infrastructure I build today (like the [BeamNG Mod Index API](https://github.com/Neon727/BeamNG-Mod-Index-API)), but it is where the journey started.

**Language**: Python
**UI Framework**: Tkinter
**Status**: Archived / Unmaintained
