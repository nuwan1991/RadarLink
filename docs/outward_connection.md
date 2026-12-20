# Outward connection (RadarLink Relay)

RadarLink by LCDR (L) WKMND Bandara
© 2026 LCDR (L) WKMND Bandara. All rights reserved.

Some sites cannot be reached from the operations room: Starlink, mobile data, or a router you can't change.
At those sites RadarLink connects **out** to the RadarLink Relay on the operations room PC, so the site needs no
port forwarding, firewall rule or admin rights.

```
radar site (RadarLink) ── encrypted, outward ──▶ operations room PC: RadarLink Relay (port 8700)
operations room viewers / OceanEye ──▶ http(s)://<operations room PC>:<site port>/   (one port per site, 8101, 8102 …)
```

Sites on the internal network don't need the relay. Viewers can keep connecting to them directly.

## Setting up

1. **Ops room PC:** run `python radarlink_relay.py` (or `RadarLink Relay`).
   1. Press **Add site…** and give the site a name.
   2. The relay shows the relay address, port, a **site key** (shown only once) and its certificate
      fingerprint.
2. **Ops room firewall:** allow incoming TCP on port 8700 and on the site ports (8101 …).
   The sites must be able to reach the operations room PC:
   - on the same network, nothing more is needed;
   - from Starlink, use the operations room's Tailscale address (100.x.x.x) or a forwarded public port.
3. **Radar site:**
   1. Open RadarLink → System tab → *Connection to the operations room*.
   2. Tick *Connect out*, then enter the relay address, port and site key.
   3. Press **Apply (restart)**.
   4. The status shows *Connected*. The relay's fingerprint is learned and kept. Check it against the
      relay window.
4. **Viewers in the operations room** open `http://<operations room PC>:8101/` for that site, or `https://` if the site uses
   HTTPS. They see the site's normal pages and log in with the site's own users.
   OceanEye can use the same address with its access key.

## Security

- The site-to-relay link is TLS. The site refuses a relay whose certificate fingerprint has changed
  (to accept a new one, press **Forget**).
- Each site has its own key. The relay keeps only a hash of it, and **Turn on/off** or **Delete** in the
  relay window stops that site straight away.
- The relay passes traffic through unchanged. Site login, roles, HTTPS (end to end, from the viewer to the
  site) and OceanEye keys all still apply. (Unless the shared copy is on, below.)
- The outward connection can only be set in the window at the site, never from the web settings page.
- Through the relay, the site sees all viewers as coming from its own PC (127.0.0.1). Its logs and its
  wrong-password lockout therefore can't tell operations room viewers apart. With the shared copy on, the relay
  tells the site each viewer's own address.

## Handover messages

Sites paired for handover (README, "Handover between sites") whose path is **through the operations room relay** send
their messages over this connection. The relay passes each one to the site it is addressed to and cannot read
it: it is encrypted with the key only those two sites hold. Sites with the **direct** path send to each other's
`/api/handover` instead. A refused message (wrong key, too old, repeated) is written to the site's security log.

## Shared copy (less data)

System tab → **Let the relay share one copy of the live picture with all its viewers** (off by default;
Apply restarts). The live picture then crosses the site's link once and the relay gives it to every viewer.

- The relay opens the viewers' connections for that site: **the relay PC sees the pictures and everything
  viewers send through it, sign-ins too**. Browsers see the relay's certificate instead of the site's.
- Every request still goes to the site, so its logins, roles and time limits still decide.
- If the relay restarts, the site sends the pictures again by itself.
- VLC, OceanEye and snapshots still pass to the site as before (each viewer its own copy).
