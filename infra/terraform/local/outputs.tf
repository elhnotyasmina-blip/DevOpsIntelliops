# Contrat de sortie commun : le meme format sera produit par terraform/aws/.
# Ansible ne lit que ce contrat et ne sait jamais sur quel cloud il tourne.
# Attention : "ip" est l'adresse PREVUE (table var.vms), pas une adresse lue sur la VM.
output "inventory" {
  description = "Nom de la VM -> role, IP prevue, id."
  value = {
    for name, vm in var.vms : name => {
      role = vm.role
      ip   = vm.ip
      id   = vmworkstation_vm.vm[name].id
    }
  }
}
