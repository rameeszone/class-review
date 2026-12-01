data "aws_ssm_parameter" "al2023" {
  name = "/aws/service/ami-amazon-linux-latest/al2023-ami-kernel-default-x86_64"
}

resource "aws_instance" "app" {
  ami                    = data.aws_ssm_parameter.al2023.insecure_value
  instance_type          = var.instance_type
  subnet_id              = aws_subnet.public.id
  vpc_security_group_ids = [aws_security_group.app.id]
  iam_instance_profile   = aws_iam_instance_profile.instance.name

  metadata_options {
    http_tokens                 = "required" # IMDSv2 only
    http_put_response_hop_limit = 1          # containers do not need instance credentials
  }

  root_block_device {
    volume_size = var.root_volume_gb
    volume_type = "gp3"
    encrypted   = true
  }

  user_data = templatefile("${path.module}/user_data.sh.tftpl", {
    region          = var.region
    hostname        = var.hostname
    project         = var.project
    registry        = split("/", aws_ecr_repository.app.repository_url)[0]
    image           = "${aws_ecr_repository.app.repository_url}:current"
    compose_version = var.compose_version
    compose_b64     = base64encode(file("${path.module}/../deploy/compose.yaml"))
    caddyfile_b64   = base64encode(file("${path.module}/../deploy/Caddyfile"))
    update_b64      = base64encode(file("${path.module}/../deploy/update.sh"))
  })
  user_data_replace_on_change = true

  lifecycle {
    ignore_changes = [ami] # a newer AMI must not replace the running server
  }

  tags = { Name = "${var.project}-app" }
}

resource "aws_eip" "app" {
  domain   = "vpc"
  instance = aws_instance.app.id
  tags     = { Name = "${var.project}-app" }
}
