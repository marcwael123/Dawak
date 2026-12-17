#!/usr/bin/env bash
# Read-only acceptance checks for the approved Learner Lab deployment.
set -euo pipefail

if [[ $# -lt 3 || $# -gt 4 ]]; then
    printf 'Usage: bash %s INSTANCE_ID EBS_VOLUME_ID S3_BUCKET [APPROVED_DATA_GIB]\n' "$0" >&2
    exit 2
fi
instance=$1
volume=$2
bucket=$3
expected_size=${4:-10} # Current proposal. Confirm the approved size before running.
if [[ ! $instance =~ ^i-[a-f0-9]+$ || ! $volume =~ ^vol-[a-f0-9]+$ || ! $expected_size =~ ^[1-9][0-9]*$ ]]; then
    printf 'Invalid EC2 instance ID, EBS volume ID or approved GiB value.\n' >&2
    exit 2
fi

region=${AWS_REGION:-us-east-1}
case "$region" in
    us-east-1|us-west-2) ;;
    *) printf 'Select a permitted Learner Lab region.\n' >&2; exit 2 ;;
esac
expected_az=${DAWAK_EXPECTED_AZ:-${region}a}
export AWS_PAGER=""

verify() {
    local label=$1 expected=$2 actual=$3
    if [[ $actual != "$expected" ]]; then
        printf 'FAIL %s: expected %s, got %s\n' "$label" "$expected" "$actual" >&2
        return 1
    fi
    printf 'PASS %s: %s\n' "$label" "$expected"
}

run_aws() {
    aws --region "$region" "$@" --output text
}

instance_settings=$(run_aws ec2 describe-instances --instance-ids "$instance" \
    --query 'Reservations[0].Instances[0].[InstanceType,Placement.AvailabilityZone,IamInstanceProfile.Arn,MetadataOptions.HttpTokens,MetadataOptions.HttpPutResponseHopLimit,MetadataOptions.HttpEndpoint]')
IFS=$'\t' read -r instance_type instance_az profile tokens hop endpoint <<< "$instance_settings"
verify 'EC2 instance type' t3.small "$instance_type"
verify 'EC2 availability zone' "$expected_az" "$instance_az"
if [[ ! $profile =~ ^arn:aws:iam::[0-9]{12}:instance-profile/LabInstanceProfile$ ]]; then
    printf 'FAIL EC2 instance profile: expected LabInstanceProfile\n' >&2
    exit 1
fi
printf 'PASS EC2 instance profile: LabInstanceProfile\n'
verify 'IMDS endpoint' enabled "$endpoint"
verify 'IMDS tokens' required "$tokens"
verify 'IMDS hop limit' 2 "$hop"

credits=$(run_aws ec2 describe-instance-credit-specifications --instance-ids "$instance" \
    --query 'InstanceCreditSpecifications[0].CpuCredits')
verify 'CPU credit mode' standard "$credits"

volume_settings=$(run_aws ec2 describe-volumes --volume-ids "$volume" \
    --query "Volumes[0].[AvailabilityZone,Encrypted,VolumeType,Size,State,(Attachments[?InstanceId=='$instance'].State | [0])]")
IFS=$'\t' read -r volume_az encrypted volume_type size volume_state attachment <<< "$volume_settings"
verify 'EBS availability zone' "$instance_az" "$volume_az"
verify 'EBS encryption' True "$encrypted"
verify 'EBS volume type' gp3 "$volume_type"
verify 'EBS volume size (GiB)' "$expected_size" "$size"
verify 'EBS volume state' in-use "$volume_state"
verify 'EBS attachment to the selected instance' attached "$attachment"

versioning=$(run_aws s3api get-bucket-versioning --bucket "$bucket" --query 'Status')
verify 'S3 bucket versioning' Enabled "$versioning"
access=$(run_aws s3api get-public-access-block --bucket "$bucket" \
    --query 'PublicAccessBlockConfiguration.[BlockPublicAcls,IgnorePublicAcls,BlockPublicPolicy,RestrictPublicBuckets]')
IFS=$'\t' read -r block_acl ignore_acl block_policy restrict_bucket <<< "$access"
verify 'S3 BlockPublicAcls' True "$block_acl"
verify 'S3 IgnorePublicAcls' True "$ignore_acl"
verify 'S3 BlockPublicPolicy' True "$block_policy"
verify 'S3 RestrictPublicBuckets' True "$restrict_bucket"
