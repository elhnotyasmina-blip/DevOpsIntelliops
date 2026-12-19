provider "vmworkstation" {
  url      = var.vmrest_url
  user     = var.vmrest_user
  password = var.vmrest_password
  https    = false
  debug    = false
}
