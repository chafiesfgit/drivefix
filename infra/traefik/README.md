# infra/traefik

`traefik.yml` is the static configuration of the gateway: one entry point (`:80`, published as `:8080`) and one
provider, Consul. Routes are not written here. Each service describes its own route in the tags of its Consul
registration (`infra/docker/entrypoint.py`): `PathPrefix(/sN)` plus a middleware that strips the prefix.
The dashboard on `:8081` is open on purpose for local work only.
