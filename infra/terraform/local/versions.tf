terraform {
  required_version = ">= 1.15.1, < 1.16.0"

  required_providers {
    vmworkstation = {
      source  = "elsudano/vmworkstation"
      version = "1.0.4"
    }
  }
}
