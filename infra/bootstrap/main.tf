terraform {
  required_version = ">= 1.11, < 2.0"
  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "~> 6.0"
    }
  }
  backend "s3" {
    key          = "bootstrap/terraform.tfstate"
    encrypt      = true
    use_lockfile = true
  }
}

variable "region" {
  type    = string
  default = "us-east-2"
}
variable "state_bucket" {
  type = string
}
variable "github_repository" {
  type    = string
  default = "ShepherdPoggers/cafeDolbeau_"
  validation {
    condition     = can(regex("^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$", var.github_repository))
    error_message = "Utiliser le format propriétaire/dépôt."
  }
}
variable "existing_oidc_provider_arn" {
  type    = string
  default = ""
}

variable "github_owner_id" {
  type    = string
  default = "146887969"
  validation {
    condition     = can(regex("^[0-9]+$", var.github_owner_id))
    error_message = "Fournir l'identifiant numérique du propriétaire GitHub."
  }
}

variable "github_repository_id" {
  type    = string
  default = "1383926134"
  validation {
    condition     = can(regex("^[0-9]+$", var.github_repository_id))
    error_message = "Fournir l'identifiant numérique du dépôt GitHub."
  }
}

provider "aws" {
  region = var.region
}

data "aws_caller_identity" "current" {}

resource "aws_iam_openid_connect_provider" "github" {
  count          = var.existing_oidc_provider_arn == "" ? 1 : 0
  url            = "https://token.actions.githubusercontent.com"
  client_id_list = ["sts.amazonaws.com"]
}

locals {
  oidc_arn     = var.existing_oidc_provider_arn != "" ? var.existing_oidc_provider_arn : aws_iam_openid_connect_provider.github[0].arn
  account      = data.aws_caller_identity.current.account_id
  artifact_arn = "arn:aws:s3:::cafedolbeau-artifacts-${local.account}-${var.region}"
  instance_iam = "arn:aws:iam::${local.account}:role/cafedolbeau-instance"
  # Format immuable GitHub : les noms seuls ne correspondent plus aux nouveaux dépôts.
  github_subject = "repo:${split("/", var.github_repository)[0]}@${var.github_owner_id}/${split("/", var.github_repository)[1]}@${var.github_repository_id}:environment:production"
}

resource "aws_iam_role" "github" {
  name                 = "cafedolbeau-github-production"
  max_session_duration = 7200
  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect    = "Allow", Action = "sts:AssumeRoleWithWebIdentity"
      Principal = { Federated = local.oidc_arn }
      Condition = { StringEquals = {
        "token.actions.githubusercontent.com:aud" = "sts.amazonaws.com"
        "token.actions.githubusercontent.com:sub" = local.github_subject
      } }
    }]
  })
}

resource "aws_iam_role_policy" "deploy" {
  name = "terraform-and-deployment"
  role = aws_iam_role.github.id
  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow", Resource = "*"
        Action = [
          "ec2:Describe*", "ec2:CreateVpc", "ec2:DeleteVpc", "ec2:ModifyVpcAttribute",
          "ec2:CreateSubnet", "ec2:DeleteSubnet", "ec2:ModifySubnetAttribute",
          "ec2:CreateInternetGateway", "ec2:DeleteInternetGateway", "ec2:AttachInternetGateway", "ec2:DetachInternetGateway",
          "ec2:CreateRouteTable", "ec2:DeleteRouteTable", "ec2:CreateRoute", "ec2:DeleteRoute",
          "ec2:AssociateRouteTable", "ec2:DisassociateRouteTable", "ec2:ReplaceRouteTableAssociation",
          "ec2:CreateSecurityGroup", "ec2:DeleteSecurityGroup", "ec2:AuthorizeSecurityGroupIngress",
          "ec2:AuthorizeSecurityGroupEgress", "ec2:RevokeSecurityGroupIngress", "ec2:RevokeSecurityGroupEgress",
          "ec2:ModifySecurityGroupRules", "ec2:ImportKeyPair", "ec2:DeleteKeyPair",
          "ec2:ValidateSecurityGroupQuotasForInterface",
          "ec2:RunInstances", "ec2:TerminateInstances", "ec2:StopInstances", "ec2:StartInstances",
          "ec2:ModifyInstanceAttribute", "ec2:ModifyInstanceMetadataOptions", "ec2:ModifyInstanceCreditSpecification",
          "ec2:AssociateIamInstanceProfile", "ec2:ReplaceIamInstanceProfileAssociation", "ec2:DisassociateIamInstanceProfile",
          "ec2:CreateTags", "ec2:DeleteTags",
          "elasticloadbalancing:Describe*", "rds:Describe*", "acm:ListCertificates", "access-analyzer:ValidatePolicy"
        ]
        Condition = { StringEquals = { "aws:RequestedRegion" = var.region } }
      },
      {
        Effect   = "Allow", Action = "s3:*"
        Resource = [local.artifact_arn, "${local.artifact_arn}/*"]
      },
      {
        Effect   = "Allow", Action = ["s3:ListBucket", "s3:GetBucketLocation"]
        Resource = "arn:aws:s3:::${var.state_bucket}"
      },
      {
        Effect   = "Allow", Action = ["s3:GetObject", "s3:PutObject"]
        Resource = "arn:aws:s3:::${var.state_bucket}/app/terraform.tfstate"
      },
      {
        Effect   = "Allow", Action = ["s3:GetObject", "s3:PutObject", "s3:DeleteObject"]
        Resource = "arn:aws:s3:::${var.state_bucket}/app/terraform.tfstate.tflock"
      },
      {
        Effect = "Allow"
        Action = [
          "iam:CreateRole", "iam:DeleteRole", "iam:GetRole", "iam:UpdateAssumeRolePolicy",
          "iam:ListRolePolicies", "iam:ListAttachedRolePolicies", "iam:GetRolePolicy", "iam:PutRolePolicy", "iam:DeleteRolePolicy",
          "iam:AttachRolePolicy", "iam:DetachRolePolicy", "iam:TagRole", "iam:UntagRole",
          "iam:CreateInstanceProfile", "iam:DeleteInstanceProfile", "iam:GetInstanceProfile",
          "iam:AddRoleToInstanceProfile", "iam:RemoveRoleFromInstanceProfile", "iam:ListInstanceProfilesForRole",
          "iam:TagInstanceProfile", "iam:UntagInstanceProfile"
        ]
        Resource = [local.instance_iam, "arn:aws:iam::${local.account}:instance-profile/cafedolbeau-instance"]
      },
      {
        Effect    = "Allow", Action = "iam:PassRole", Resource = local.instance_iam
        Condition = { StringEquals = { "iam:PassedToService" = "ec2.amazonaws.com" } }
      },
      {
        Effect = "Allow"
        Resource = ["arn:aws:elasticloadbalancing:${var.region}:${local.account}:loadbalancer/app/cafedolbeau/*",
          "arn:aws:elasticloadbalancing:${var.region}:${local.account}:listener/app/cafedolbeau/*/*",
        "arn:aws:elasticloadbalancing:${var.region}:${local.account}:targetgroup/cafedolbeau-app/*"]
        Action = ["elasticloadbalancing:CreateLoadBalancer", "elasticloadbalancing:DeleteLoadBalancer",
          "elasticloadbalancing:ModifyLoadBalancerAttributes", "elasticloadbalancing:SetSecurityGroups",
          "elasticloadbalancing:SetSubnets", "elasticloadbalancing:CreateTargetGroup", "elasticloadbalancing:DeleteTargetGroup",
          "elasticloadbalancing:ModifyTargetGroup", "elasticloadbalancing:ModifyTargetGroupAttributes",
          "elasticloadbalancing:CreateListener", "elasticloadbalancing:ModifyListener", "elasticloadbalancing:DeleteListener",
          "elasticloadbalancing:AddTags", "elasticloadbalancing:RemoveTags",
        "elasticloadbalancing:RegisterTargets", "elasticloadbalancing:DeregisterTargets"]
      },
      {
        Effect = "Allow"
        Resource = ["arn:aws:rds:${var.region}:${local.account}:db:cafedolbeau-*",
          "arn:aws:rds:${var.region}:${local.account}:subgrp:cafedolbeau",
        "arn:aws:rds:${var.region}:${local.account}:snapshot:cafedolbeau-*"]
        Action = ["rds:CreateDBInstance", "rds:ModifyDBInstance", "rds:CreateDBSubnetGroup", "rds:ModifyDBSubnetGroup",
          "rds:AddTagsToResource", "rds:RemoveTagsFromResource", "rds:ListTagsForResource",
        "rds:CreateDBSnapshot", "rds:RestoreDBInstanceToPointInTime"]
      },
      {
        Effect = "Allow", Resource = "arn:aws:acm:${var.region}:${local.account}:certificate/*"
        Action = ["acm:DescribeCertificate", "acm:GetCertificate", "acm:DeleteCertificate", "acm:AddTagsToCertificate",
        "acm:RemoveTagsFromCertificate", "acm:ListTagsForCertificate"]
      },
      {
        Effect    = "Allow", Resource = "*", Action = "acm:RequestCertificate"
        Condition = { StringEquals = { "aws:RequestedRegion" = var.region } }
      },
      {
        Effect    = "Allow", Resource = "arn:aws:iam::${local.account}:role/aws-service-role/*"
        Action    = "iam:CreateServiceLinkedRole"
        Condition = { StringEquals = { "iam:AWSServiceName" = ["elasticloadbalancing.amazonaws.com", "rds.amazonaws.com"] } }
      },
      {
        Effect   = "Allow", Action = "ssm:SendCommand"
        Resource = "arn:aws:ssm:${var.region}::document/AWS-RunShellScript"
      },
      {
        Effect    = "Allow", Action = "ssm:SendCommand"
        Resource  = "arn:aws:ec2:${var.region}:${local.account}:instance/*"
        Condition = { StringEquals = { "ssm:resourceTag/Project" = "cafedolbeau" } }
      },
      {
        Effect    = "Allow", Resource = "*"
        Action    = ["ssm:DescribeInstanceInformation", "ssm:GetCommandInvocation", "ssm:ListCommandInvocations"]
        Condition = { StringEquals = { "aws:RequestedRegion" = var.region } }
      }
    ]
  })
}

output "github_role_arn" {
  value = aws_iam_role.github.arn
}

output "existing_oidc_provider_arn" {
  value = var.existing_oidc_provider_arn
}
