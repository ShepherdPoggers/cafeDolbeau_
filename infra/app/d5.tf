# La préparation conserve les entrées et le type de l'EC2 D4.
moved {
  from = aws_vpc_security_group_ingress_rule.http
  to   = aws_vpc_security_group_ingress_rule.http[0]
}
moved {
  from = aws_vpc_security_group_ingress_rule.https
  to   = aws_vpc_security_group_ingress_rule.https[0]
}

variable "deployment_phase" {
  type    = string
  default = "prepare"
  validation {
    condition     = contains(["prepare", "cutover", "rolling", "fresh_prepare", "fresh"], var.deployment_phase)
    error_message = "Choisir prepare, cutover, rolling, fresh_prepare ou fresh."
  }
}
variable "public_domain" {
  type = string
  validation {
    condition     = can(regex("^[a-z0-9][a-z0-9.-]+\\.[a-z]{2,}$", var.public_domain))
    error_message = "Fournir le domaine public sans protocole."
  }
}
variable "certificate_ready" {
  type    = bool
  default = false
}
variable "rds_engine_version" {
  type = string
  validation {
    condition     = can(regex("^17\\.[0-9]+$", var.rds_engine_version))
    error_message = "Figer une version mineure PostgreSQL 17 disponible dans la région."
  }
}
variable "rds_password" {
  type      = string
  sensitive = true
  ephemeral = true
}
variable "rds_password_version" {
  type    = number
  default = 1
}

data "aws_availability_zones" "available" {
  state = "available"
}
locals {
  second_az = [for az in data.aws_availability_zones.available.names : az if az != aws_subnet.public.availability_zone][0]
}
resource "aws_subnet" "public_second" {
  vpc_id                  = aws_vpc.main.id
  cidr_block              = "10.42.2.0/24"
  availability_zone       = local.second_az
  map_public_ip_on_launch = true
}
resource "aws_route_table_association" "public_second" {
  subnet_id      = aws_subnet.public_second.id
  route_table_id = aws_route_table.public.id
}
resource "aws_subnet" "database" {
  for_each = {
    first  = { cidr = "10.42.11.0/24", az = aws_subnet.public.availability_zone }
    second = { cidr = "10.42.12.0/24", az = local.second_az }
  }
  vpc_id            = aws_vpc.main.id
  cidr_block        = each.value.cidr
  availability_zone = each.value.az
}
resource "aws_route_table" "database" {
  vpc_id = aws_vpc.main.id
}
resource "aws_route_table_association" "database" {
  for_each       = aws_subnet.database
  subnet_id      = each.value.id
  route_table_id = aws_route_table.database.id
}
resource "aws_security_group" "alb" {
  name_prefix = "cafedolbeau-alb-"
  vpc_id      = aws_vpc.main.id
}
resource "aws_security_group" "database" {
  name_prefix = "cafedolbeau-rds-"
  vpc_id      = aws_vpc.main.id
}
resource "aws_vpc_security_group_ingress_rule" "alb" {
  for_each          = toset(["80", "443"])
  security_group_id = aws_security_group.alb.id
  cidr_ipv4         = "0.0.0.0/0"
  ip_protocol       = "tcp"
  from_port         = tonumber(each.value)
  to_port           = tonumber(each.value)
}
resource "aws_vpc_security_group_egress_rule" "alb_app" {
  security_group_id            = aws_security_group.alb.id
  referenced_security_group_id = aws_security_group.main.id
  ip_protocol                  = "tcp"
  from_port                    = 8080
  to_port                      = 8080
}
resource "aws_vpc_security_group_ingress_rule" "application" {
  security_group_id            = aws_security_group.main.id
  referenced_security_group_id = aws_security_group.alb.id
  ip_protocol                  = "tcp"
  from_port                    = 8080
  to_port                      = 8080
}
resource "aws_vpc_security_group_ingress_rule" "database" {
  security_group_id            = aws_security_group.database.id
  referenced_security_group_id = aws_security_group.main.id
  ip_protocol                  = "tcp"
  from_port                    = 5432
  to_port                      = 5432
}
resource "aws_vpc_security_group_egress_rule" "database" {
  security_group_id            = aws_security_group.main.id
  referenced_security_group_id = aws_security_group.database.id
  ip_protocol                  = "tcp"
  from_port                    = 5432
  to_port                      = 5432
}
resource "aws_vpc_security_group_egress_rule" "packages" {
  security_group_id = aws_security_group.main.id
  cidr_ipv4         = "0.0.0.0/0"
  ip_protocol       = "tcp"
  from_port         = 80
  to_port           = 80
}
resource "aws_instance" "second" {
  ami                         = aws_instance.main.ami
  instance_type               = "t3.micro"
  subnet_id                   = aws_subnet.public_second.id
  vpc_security_group_ids      = [aws_security_group.main.id]
  iam_instance_profile        = aws_iam_instance_profile.main.name
  associate_public_ip_address = true
  user_data                   = file("${path.module}/user-data.sh")
  user_data_replace_on_change = false
  metadata_options {
    http_tokens                 = "required"
    http_put_response_hop_limit = 1
  }
  root_block_device {
    volume_size = 30
    volume_type = "gp3"
    encrypted   = true
  }
  credit_specification {
    cpu_credits = "standard"
  }
  tags = { Name = "cafedolbeau-production-2" }
  lifecycle {
    prevent_destroy = true
    ignore_changes  = [ami]
  }
  depends_on = [aws_route_table_association.public_second, aws_iam_role_policy_attachment.ssm, aws_iam_role_policy.artifacts]
}
resource "aws_db_subnet_group" "main" {
  name       = "cafedolbeau"
  subnet_ids = [for subnet in aws_subnet.database : subnet.id]
}
resource "aws_db_instance" "main" {
  identifier                 = "cafedolbeau-production"
  engine                     = "postgres"
  engine_version             = var.rds_engine_version
  instance_class             = "db.t3.micro"
  allocated_storage          = 20
  storage_type               = "gp3"
  storage_encrypted          = true
  db_name                    = "cafe_dolbeau"
  username                   = "cafe_dolbeau"
  password_wo                = var.rds_password
  password_wo_version        = var.rds_password_version
  db_subnet_group_name       = aws_db_subnet_group.main.name
  vpc_security_group_ids     = [aws_security_group.database.id]
  publicly_accessible        = false
  multi_az                   = false
  backup_retention_period    = 7
  backup_window              = "07:00-07:30"
  maintenance_window         = "sun:08:00-sun:08:30"
  deletion_protection        = true
  skip_final_snapshot        = false
  final_snapshot_identifier  = "cafedolbeau-final-preserved"
  delete_automated_backups   = false
  auto_minor_version_upgrade = false
  copy_tags_to_snapshot      = true
  lifecycle {
    prevent_destroy = true
  }
}
resource "aws_lb" "main" {
  name                       = "cafedolbeau"
  load_balancer_type         = "application"
  internal                   = false
  security_groups            = [aws_security_group.alb.id]
  subnets                    = [aws_subnet.public.id, aws_subnet.public_second.id]
  enable_deletion_protection = true
}
resource "aws_lb_target_group" "application" {
  name                 = "cafedolbeau-app"
  port                 = 8080
  protocol             = "HTTP"
  vpc_id               = aws_vpc.main.id
  deregistration_delay = 30
  health_check {
    path                = "/healthz"
    matcher             = "200"
    interval            = 10
    timeout             = 5
    healthy_threshold   = 2
    unhealthy_threshold = 2
  }
  stickiness {
    type    = "lb_cookie"
    enabled = false
  }
}
# Les inscriptions sont contrôlées par le coordinateur (drainage/retour sain).
resource "aws_acm_certificate" "main" {
  domain_name       = var.public_domain
  validation_method = "DNS"
  lifecycle {
    create_before_destroy = true
  }
}
resource "aws_acm_certificate_validation" "main" {
  count           = var.certificate_ready ? 1 : 0
  certificate_arn = aws_acm_certificate.main.arn
}
resource "aws_lb_listener" "http" {
  load_balancer_arn = aws_lb.main.arn
  port              = 80
  protocol          = "HTTP"
  default_action {
    type = "redirect"
    redirect {
      host        = var.public_domain
      port        = "443"
      protocol    = "HTTPS"
      status_code = "HTTP_301"
    }
  }
}
resource "aws_lb_listener" "https" {
  count             = var.certificate_ready ? 1 : 0
  load_balancer_arn = aws_lb.main.arn
  port              = 443
  protocol          = "HTTPS"
  ssl_policy        = "ELBSecurityPolicy-TLS13-1-2-2021-06"
  certificate_arn   = aws_acm_certificate_validation.main[0].certificate_arn
  default_action {
    type             = "forward"
    target_group_arn = aws_lb_target_group.application.arn
  }
}
output "instance_ids" {
  value = [aws_instance.main.id, aws_instance.second.id]
}
output "alb_dns" {
  value = aws_lb.main.dns_name
}
output "target_group_arn" {
  value = aws_lb_target_group.application.arn
}
output "rds_host" {
  value = aws_db_instance.main.address
}
output "rds_identifier" {
  value = aws_db_instance.main.identifier
}
output "deployment_phase" {
  value = var.deployment_phase
}
output "certificate_dns_records" {
  value = aws_acm_certificate.main.domain_validation_options
}
output "certificate_arn" {
  value = aws_acm_certificate.main.arn
}
