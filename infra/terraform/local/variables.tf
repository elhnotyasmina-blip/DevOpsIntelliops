variable "vmrest_url" {
  description = "URL de l'API vmrest vue depuis la VM de controle (IP de l'hote sur VMnet8). Doit se terminer par /api."
  type        = string

  validation {
    condition     = endswith(var.vmrest_url, "/api")
    error_message = "L'URL doit se terminer par /api (sinon l'API repond 404, voir piege P2)."
  }
}

variable "vmrest_user" {
  description = "Utilisateur de l'API vmrest (cree avec vmrest.exe -C)."
  type        = string
}

variable "vmrest_password" {
  description = "Mot de passe vmrest. A fournir par la variable d'environnement TF_VAR_vmrest_password, jamais dans un fichier."
  type        = string
  sensitive   = true
}

variable "template_vm_id" {
  description = "ID (retourne par GET /api/vms) de la VM modele ETEINTE a cloner."
  type        = string
}

variable "vm_storage_path" {
  description = "Dossier Windows ou Workstation stocke les VM (Edit > Preferences > Workspace), sans antislash final."
  type        = string
}

variable "vms" {
  description = "Table des VM a creer. La cle est le nom de la VM."
  type = map(object({
    role        = string
    cpu         = number
    ram_mb      = number
    ip          = string
    description = string
  }))

  validation {
    condition     = alltrue([for vm in values(var.vms) : vm.cpu >= 1 && vm.ram_mb >= 1024])
    error_message = "Chaque VM doit avoir au moins 1 CPU et 1024 Mo de RAM."
  }

  validation {
    condition     = alltrue([for vm in values(var.vms) : can(cidrnetmask("${vm.ip}/32"))])
    error_message = "Chaque ip doit etre une adresse IPv4 (remplacer X par le sous-reseau VMnet8)."
  }

  validation {
    condition     = length(distinct([for vm in values(var.vms) : vm.ip])) == length(var.vms)
    error_message = "Deux VM ont la meme ip."
  }

  # A etendre des qu'un nouveau role est ajoute.
  validation {
    condition     = alltrue([for vm in values(var.vms) : contains(["app", "data", "llm", "monitoring"], vm.role)])
    error_message = "Role inconnu : app, data, llm ou monitoring."
  }
}
