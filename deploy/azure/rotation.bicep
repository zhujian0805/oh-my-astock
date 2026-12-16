param image string

resource jobEnvironment 'Microsoft.App/managedEnvironments@2025-01-01' existing = {
  name: 'cae-oh-my-astock'
}
resource writer 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' existing = {
  name: 'id-stock-rotation-writer'
}
resource job 'Microsoft.App/jobs@2025-01-01' = {
  name: 'stock-rotation-refresh'
  location: 'eastasia'
  identity: {
    type: 'UserAssigned'
    userAssignedIdentities: { '${writer.id}': {} }
  }
  properties: {
    environmentId: jobEnvironment.id
    workloadProfileName: 'Consumption'
    configuration: {
      triggerType: 'Schedule'
      replicaTimeout: 600
      replicaRetryLimit: 1
      scheduleTriggerConfig: {
        // 08:15 (late publications) and 18:15 Beijing time on weekdays.
        cronExpression: '15 0,10 * * 1-5'
        parallelism: 1
        replicaCompletionCount: 1
      }
    }
    template: {
      containers: [
        {
          name: 'rotation'
          image: image
          command: ['python', '-B', 'rotation.py']
          resources: { cpu: json('0.25'), memory: '0.5Gi' }
          env: [
            { name: 'ROTATION_CLIENT_ID', value: writer.properties.clientId }
            { name: 'ROTATION_BLOB_URL', value: 'https://stohmyastockd4de.blob.${environment().suffixes.storage}/rotation/sw1.json' }
          ]
        }
      ]
    }
  }
}
