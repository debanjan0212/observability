# Infrastructure

The `terraform` module provisions a cloud-agnostic Docker host contract: a container network and Collector container. It is suitable for local development and can be adapted to ECS, Cloud Run, Kubernetes, or VMs by replacing the runtime wrapper. `terragrunt` demonstrates reusable environment inputs. OpenTofu uses the same HCL and commands (`tofu init`, `tofu plan`, `tofu apply`).
