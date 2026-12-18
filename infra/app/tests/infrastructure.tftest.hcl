mock_provider "aws" {
  mock_data "aws_caller_identity" {
    defaults = {
      account_id = "123456789012"
    }
  }
  mock_data "aws_ami" {
    defaults = {
      id = "ami-0123456789abcdef0"
    }
  }
  mock_data "aws_availability_zones" {
    defaults = {
      names = ["us-east-2a", "us-east-2b"]
    }
  }
  mock_resource "aws_subnet" {
    defaults = {
      availability_zone = "us-east-2a"
    }
  }
}

variables {
  # Les scénarios ne doivent pas hériter du mode du pipeline qui les lance.
  deployment_phase   = "prepare"
  ssh_allowed_cidrs  = ["203.0.113.10/32"]
  ssh_public_key     = "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAITestKeyOnly"
  public_domain      = "cafe.example.com"
  rds_engine_version = "17.9"
  rds_password       = "FictifUniquementPourTests1234567890"
}

run "ubuntu_small_encrypted_disk" {
  command = plan
  assert {
    condition     = aws_instance.main.instance_type == "t3.small"
    error_message = "L'instance doit rester une t3.small."
  }
  assert {
    condition     = aws_instance.main.root_block_device[0].volume_size == 30 && aws_instance.main.root_block_device[0].encrypted && aws_instance.main.root_block_device[0].volume_type == "gp3"
    error_message = "Le disque doit être un gp3 chiffré de 30 Gio."
  }
  assert {
    condition     = aws_instance.main.metadata_options[0].http_tokens == "required"
    error_message = "IMDSv2 est obligatoire."
  }
  assert {
    condition     = aws_vpc_security_group_ingress_rule.http[0].from_port == 80 && aws_vpc_security_group_ingress_rule.http[0].to_port == 80
    error_message = "HTTP public doit rester limité au port TCP 80."
  }
  assert {
    condition     = aws_vpc_security_group_ingress_rule.https[0].from_port == 443 && aws_vpc_security_group_ingress_rule.https[0].to_port == 443 && aws_vpc_security_group_ingress_rule.https[0].ip_protocol == "tcp" && aws_vpc_security_group_ingress_rule.https[0].cidr_ipv4 == "0.0.0.0/0"
    error_message = "HTTPS public doit être ouvert sur le port TCP 443 uniquement."
  }
  assert {
    condition     = alltrue([for rule in aws_vpc_security_group_ingress_rule.ssh : rule.cidr_ipv4 != "0.0.0.0/0" && rule.from_port == 22 && rule.to_port == 22])
    error_message = "SSH doit rester restreint ; seuls les ports applicatifs 80 et 443 sont publics."
  }
}

run "d5_private_database_and_alb_chain" {
  command = plan
  variables {
    deployment_phase = "rolling"
  }
  assert {
    condition     = aws_instance.main.instance_type == "t3.micro" && aws_instance.second.instance_type == "t3.micro"
    error_message = "Les deux EC2 D5 doivent être des t3.micro."
  }
  assert {
    condition     = length(aws_vpc_security_group_ingress_rule.http) == 0 && length(aws_vpc_security_group_ingress_rule.https) == 0 && length(aws_vpc_security_group_ingress_rule.ssh) == 0
    error_message = "Aucun accès public direct ni SSH après bascule."
  }
  assert {
    condition     = !aws_db_instance.main.publicly_accessible && !aws_db_instance.main.multi_az && aws_db_instance.main.storage_encrypted && aws_db_instance.main.deletion_protection && aws_db_instance.main.backup_retention_period == 1 && !aws_db_instance.main.skip_final_snapshot
    error_message = "RDS doit être privé, Single-AZ, chiffré et protégé avec un jour de sauvegardes."
  }
  assert {
    condition     = aws_vpc_security_group_ingress_rule.application.from_port == 8080 && aws_vpc_security_group_ingress_rule.application.to_port == 8080 && aws_vpc_security_group_ingress_rule.database.from_port == 5432 && aws_vpc_security_group_ingress_rule.database.to_port == 5432
    error_message = "Seuls 8080 vers l'application et 5432 vers RDS sont permis."
  }
  assert {
    condition     = aws_lb_target_group.application.health_check[0].path == "/healthz" && !aws_lb_target_group.application.stickiness[0].enabled
    error_message = "Healthcheck applicatif et sessions partagées sans affinité."
  }
}

run "reject_public_ssh" {
  command = plan
  variables {
    ssh_allowed_cidrs = ["0.0.0.0/0"]
  }
  expect_failures = [var.ssh_allowed_cidrs]
}

run "fresh_preparation_is_micro_and_filtered" {
  command = plan
  variables {
    deployment_phase = "fresh_prepare"
  }
  assert {
    condition     = aws_instance.main.instance_type == "t3.micro" && aws_instance.second.instance_type == "t3.micro"
    error_message = "Une installation neuve crée directement deux t3.micro."
  }
  assert {
    condition     = length(aws_vpc_security_group_ingress_rule.http) == 0 && length(aws_vpc_security_group_ingress_rule.https) == 0 && length(aws_vpc_security_group_ingress_rule.ssh) == 0 && aws_vpc_security_group_egress_rule.outbound.to_port == 443
    error_message = "Une installation neuve ne doit jamais ouvrir les entrées historiques D4."
  }
}

run "cutover_is_micro_and_filtered" {
  command = plan
  variables {
    deployment_phase = "cutover"
  }
  assert {
    condition     = aws_instance.main.instance_type == "t3.micro" && aws_instance.second.instance_type == "t3.micro"
    error_message = "La bascule utilise deux t3.micro."
  }
  assert {
    condition     = length(aws_vpc_security_group_ingress_rule.http) == 0 && length(aws_vpc_security_group_ingress_rule.https) == 0 && length(aws_vpc_security_group_ingress_rule.ssh) == 0
    error_message = "La bascule retire les accès directs D4."
  }
}

run "multiple_public_keys" {
  command = plan
  variables {
    ssh_public_key = ""
    ssh_public_keys = [
      "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAITestKeyOnly elliot",
      "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAISecondKeyOnly collegue",
      "ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAITestKeyOnly elliot"
    ]
  }
  assert {
    condition     = length(output.ssh_public_keys) == 2
    error_message = "Toutes les clés distinctes doivent être autorisées."
  }
}

run "reject_invalid_public_key" {
  command = plan
  variables {
    ssh_public_keys = ["ceci-n-est-pas-une-cle"]
  }
  expect_failures = [var.ssh_public_keys]
}

run "reject_missing_public_keys" {
  command = plan
  variables {
    ssh_public_key  = ""
    ssh_public_keys = []
  }
  expect_failures = [var.ssh_public_keys]
}

run "reject_empty_ssh" {
  command = plan
  variables {
    ssh_allowed_cidrs = []
  }
  expect_failures = [var.ssh_allowed_cidrs]
}

run "reject_ipv6_ssh" {
  command = plan
  variables {
    ssh_allowed_cidrs = ["2001:db8::1/32"]
  }
  expect_failures = [var.ssh_allowed_cidrs]
}
