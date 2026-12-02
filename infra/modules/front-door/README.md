# front-door module — CloudFront → WAF → ALB → app

Public entry point for the stack:

```
Internet → CloudFront (edge cache, optional edge WAF)
         → Application Load Balancer (public)
         → WAFv2 Web ACL (regional, managed rule groups + rate limit)
         → app/Odoo box (target group, port 8069)
```

## Use
It is already wired into the root stack (`infra/main.tf`), gated by `enable_front_door`:
```hcl
module "front_door" {
  source             = "./modules/front-door"
  count              = var.enable_front_door ? 1 : 0
  name               = "anas-infra"
  vpc_id             = module.pharmacy.vpc_id
  public_subnet_ids  = module.pharmacy.public_subnet_ids   # two subnets, two AZs
  target_instance_id = module.pharmacy.app_instance_id
  target_port        = 8069
  enable_waf         = true
  enable_cloudfront  = true
  waf_rate_limit     = 2000
}
```
Turn it on with `-var enable_front_door=true` (or set it in tfvars). Outputs surface as
`front_door_url`, `front_door_alb_dns`, `front_door_cloudfront_domain` at the root.

## Prerequisites / notes
- **ALB needs ≥ 2 subnets in different AZs.** The base `pharmacy-infra` module now creates a
  second public subnet (`public_subnet_b_cidr`, default `10.42.2.0/24`) in AZ[1] and exposes
  `public_subnet_ids` — this module consumes that directly.
- **WAF scopes differ.** This module makes a **REGIONAL** Web ACL and associates it with the
  ALB. CloudFront requires a **CLOUDFRONT**-scope Web ACL created in **us-east-1** — create that
  separately and pass its ARN via `cloudfront_web_acl_arn` to also protect the edge.
- **HTTPS is optional.** With `certificate_arn` set (an ACM cert), port 80 redirects to 443 and
  the ALB serves HTTPS; without it, the ALB serves HTTP:80 and CloudFront still gives you HTTPS
  at the edge via its default `*.cloudfront.net` certificate.
- Managed rule groups are toggled via `waf_managed_rule_groups` (Common, KnownBadInputs, SQLi,
  IP reputation by default).

Outputs: `front_door_url`, `cloudfront_domain_name`, `alb_dns_name`, `waf_web_acl_arn`,
`target_group_arn`.
