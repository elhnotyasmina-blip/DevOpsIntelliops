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

# Inventaire Ansible (un groupe par role), derive de la meme table :
#   ./tf.sh output ansible_inventory > inventaire.json
output "ansible_inventory" {
  description = "Inventaire Ansible : un groupe par role, ansible_host = IP prevue."
  value = {
    all = {
      children = {
        for role in distinct([for vm in values(var.vms) : vm.role]) : role => {
          hosts = { for name, vm in var.vms : name => { ansible_host = vm.ip } if vm.role == role }
        }
      }
    }
  }
}
