# Un seul bloc pour toutes les VM : on ajoute une VM en ajoutant une ligne dans var.vms.
# Toujours lancer avec -parallelism=1 (vmrest ne gere pas les appels simultanes) : voir tf.sh.
resource "vmworkstation_vm" "vm" {
  for_each = var.vms

  sourceid     = var.template_vm_id
  denomination = each.key
  description  = each.value.description
  path         = "${var.vm_storage_path}\\${each.key}\\${each.key}.vmx"
  processors   = each.value.cpu
  memory       = each.value.ram_mb
}
