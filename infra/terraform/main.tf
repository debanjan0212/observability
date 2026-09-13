terraform {
  required_version = ">= 1.5.0"
  required_providers {
    docker = {
      source  = "kreuzwerker/docker"
      version = "~> 3.0"
    }
  }
}
variable "collector_image" {
  type    = string
  default = "otel/opentelemetry-collector-contrib:latest"
}
variable "backend_endpoint" {
  type = string
}
resource "docker_network" "otel" {
  name = "otel-network"
}
resource "docker_container" "collector" {
  name  = "otel-collector"
  image = var.collector_image
  networks_advanced { name = docker_network.otel.name }
  ports {
    internal = 4317
    external = 4317
  }
  ports {
    internal = 4318
    external = 4318
  }
  env = ["OTEL_BACKEND_OTLP_ENDPOINT=${var.backend_endpoint}"]
  volumes {
    host_path      = abspath("${path.module}/../../collector/otel-collector.yaml")
    container_path = "/etc/otelcol-contrib/config.yaml"
  }
  command = ["--config=/etc/otelcol-contrib/config.yaml"]
}
