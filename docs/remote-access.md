# Remote access with Tailscale

Tailscale puts the machine and your phone on a private network that works from anywhere,
with no router changes. Traffic between devices is encrypted end to end (WireGuard).

## On the machine

```bash
curl -fsSL https://tailscale.com/install.sh | sh
sudo tailscale up --hostname=bob          # prints a login URL; open it and sign in
tailscale ip -4                           # 100.x.y.z
tailscale status
```

## HTTPS addresses (optional, recommended)

Enable **Serve** / HTTPS certificates for your tailnet in the Tailscale admin console
(the first `tailscale serve` prints the exact link), then:

```bash
sudo tailscale serve --bg --https=443  http://127.0.0.1:4096    # web UI
sudo tailscale serve --bg --https=8443 http://127.0.0.1:8090    # ntfy
sudo tailscale serve --bg --https=10000 http://127.0.0.1:8100   # hub: dashboard, voice, images
tailscale serve status
```

This gives `https://bob.<tailnet>.ts.net`, `…:8443` and `…:10000` with a Let's Encrypt
certificate that Tailscale renews. They are reachable only from devices on your tailnet.
Point ntfy at its new address so notification links work:

```bash
sed -i 's|^base-url:.*|base-url: "https://bob.<tailnet>.ts.net:8443"|' ~/ntfy/server.yml && sudo docker restart ntfy
```

Tailscale Serve only offers HTTPS on ports 443, 8443 and 10000, which is why the hub uses 10000.
The hub's voice tab needs HTTPS: browsers only allow the microphone on secure pages.

Note: `tailscale serve` waits silently if Serve is not enabled yet. Run it with `timeout 15` the first time to see the message.

## On the phone

Install Tailscale from the Play Store, sign in with the same account, keep it switched on.
Then use the addresses in [usage](usage.md#phone).

## Why not open ports instead

Self-hosted WireGuard also works but needs a port forward on the router and dynamic DNS.
Exposing the web UI directly to the internet is not recommended: it gives a shell with your user's rights
behind a single password.
