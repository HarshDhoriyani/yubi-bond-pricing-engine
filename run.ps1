$ErrorActionPreference = "Stop"
$imageId = docker build --quiet --tag yubi-bond .
if ($LASTEXITCODE -ne 0) {
    exit $LASTEXITCODE
}

docker run --rm $imageId
exit $LASTEXITCODE
