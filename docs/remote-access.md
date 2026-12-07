# Remote access with Tailscale

At home the Mac reaches the server over the LAN. Tailscale makes the same SSH link work from anywhere, with no
router changes, and is the base for using the models from a phone later. Traffic is encrypted end to end (WireGuard).

## On the server

```bash
curl -fsSL https://tailscale.com/install.sh | sh
sudo tailscale up --hostname=bob          # prints a login URL; open it and sign in
tailscale ip -4                           # 100.x.y.z
```

`tailscaled` starts at boot. Nothing is served over Tailscale by default: SSH is the only way in.

## Using it from the Mac

Install Tailscale on the Mac, sign in to the same account, then point the harness at the Tailscale name:

```bash
echo "you@bob" > ~/harness/config/bob-host     # or you@bob.<tailnet>.ts.net
./harness/install.sh                           # re-renders the tunnel with the new host
```

The tunnel then works on any network. On the home network the LAN address is a little faster.

## Phones and other devices (later)

The models are only on `localhost` on the server. To reach them from a phone you would add something on the server
that the phone can talk to, for example `tailscale serve` in front of a web UI, reachable only from your tailnet.
Keep anything like that behind Tailscale: an agent UI open to the internet is a shell with your rights behind one
password.

Note: `tailscale serve` waits silently if Serve is not enabled for the tailnet yet. Run it with `timeout 15` the
first time to see the enable link.
