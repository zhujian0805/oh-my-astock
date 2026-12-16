// Deploy alongside the existing East Asia app in the same resource group.
param image string

resource reader 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' existing = {
  name: 'id-oh-my-astock'
}

resource primary 'Microsoft.App/containerApps@2025-01-01' existing = {
  name: 'oh-my-astock-api'
}

var regions = [
  { suffix: 'sea', location: 'southeastasia' }
  { suffix: 'jpe', location: 'japaneast' }
]

resource environments 'Microsoft.App/managedEnvironments@2025-01-01' existing = [for region in regions: {
  name: 'cae-oh-my-astock-${region.suffix}'
}]

resource apps 'Microsoft.App/containerApps@2025-01-01' = [for (region, i) in regions: {
  name: 'oh-my-astock-api-${region.suffix}'
  location: region.location
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: { '${reader.id}': {} }
  }
  properties: {
    environmentId: environments[i].id
    workloadProfileName: 'Consumption'
    configuration: {
      activeRevisionsMode: 'Single'
      ingress: {
        external: true
        targetPort: 8080
        allowInsecure: false
      }
      secrets: [
        {
          name: 'origin-key'
          value: first(filter(primary.listSecrets().value, s => s.name == 'origin-key'))!.value
        }
      ]
    }
    template: {
      containers: [
        {
          name: 'api'
          image: image
          resources: {
            cpu: json('0.25')
            memory: '0.5Gi'
          }
          env: [
            { name: 'ASTOCK_ORIGIN_KEY', secretRef: 'origin-key' }
            { name: 'ROTATION_CLIENT_ID', value: reader.properties.clientId }
            { name: 'ROTATION_BLOB_URL', value: 'https://stohmyastockd4de.blob.${environment().suffixes.storage}/rotation/sw1.json' }
          ]
        }
      ]
      scale: {
        minReplicas: 0
        maxReplicas: 1
      }
    }
  }
}]

output hosts array = [for (region, i) in regions: apps[i].properties.configuration.ingress.fqdn]
