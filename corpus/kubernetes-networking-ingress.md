# Kubernetes Networking, Services, and Ingress Architecture

## Pod-to-Pod Networking Model
Every Pod receives a routable cluster-wide IP address without NAT between pods. Container Network Interface (CNI) plugins such as Cilium (eBPF-based) or Calico program packet forwarding across nodes using VXLAN encapsulation or BGP direct routing.

## Service Types and Endpoint Slices
Kubernetes Services provide a stable virtual IP (ClusterIP) front-ending dynamic pod endpoints tracked by `EndpointSlice` objects (default limit of 100 endpoints per slice).
- **ClusterIP:** Internal load-balanced VIP programmed via `kube-proxy` iptables/IPVS or eBPF socket-level load balancing.
- **Headless Service (`clusterIP: None`):** Returns individual Pod A/AAAA records directly via CoreDNS, required for stateful quorum protocols such as Raft, etcd, and PostgreSQL streaming replicas.
- **LoadBalancer:** Provisions a cloud L4 network load balancer forwarding traffic to NodePorts with `externalTrafficPolicy: Local` to preserve client source IPs.

## Gateway API vs. Ingress
Modern clusters are migrating from legacy `networking.k8s.io/v1` Ingress resources to **Gateway API** (`GatewayClass`, `Gateway`, `HTTPRoute`). Gateway API separates infrastructure ownership from route definitions, supports weighted canary traffic splitting natively, and standardizes header-based routing and TLS termination without vendor-specific annotations.

## CoreDNS and Connection Timeouts
CoreDNS resolves cluster domains (`<svc>.<ns>.svc.cluster.local`) with default `ndots:5` in `/etc/resolv.conf`. High-throughput services often set `ndots:2` or append a trailing dot on external domains to eliminate unnecessary 4-step internal DNS search lookups that inflate p99 latency.
