param image string
param collectorImage string = ''
param marketCodes string = '600000,600519,000001,300750'

resource jobEnvironment 'Microsoft.App/managedEnvironments@2025-01-01' existing = {
  name: 'cae-oh-my-astock'
}
resource writer 'Microsoft.ManagedIdentity/userAssignedIdentities@2023-01-31' existing = {
  name: 'id-stock-rotation-writer'
}
var jobs = [
  { name: 'rotation', image: image, script: 'rotation.py', cron: '15 0,10 * * 1-5' }
  { name: 'market', image: collectorImage, script: 'refresh_market.py', cron: '30 10 * * 1-5' }
  { name: 'universe', image: collectorImage, script: 'universe.py', cron: '0 12 * * 1-5' }
]
resource job 'Microsoft.App/jobs@2025-01-01' = [for task in jobs: if (!empty(task.image)) {
  name: 'stock-${task.name}-refresh'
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
      replicaTimeout: task.name == 'universe' ? 7200 : 600
      replicaRetryLimit: 1
      scheduleTriggerConfig: {
        // Rotation 08:15 and 18:15, watchlist 18:30, all shares 20:00 Beijing time.
        cronExpression: task.cron
        parallelism: 1
        replicaCompletionCount: 1
      }
    }
    template: {
      containers: [
        {
          name: task.name
          image: task.image
          command: ['python', '-B', task.script]
          resources: task.name != 'rotation' ? { cpu: json('0.5'), memory: '1Gi' } : { cpu: json('0.25'), memory: '0.5Gi' }
          env: [
            { name: 'MARKET_CODES', value: marketCodes }
            { name: 'ROTATION_CLIENT_ID', value: writer.properties.clientId }
            { name: 'ROTATION_BLOB_URL', value: 'https://stohmyastockd4de.blob.${environment().suffixes.storage}/rotation/sw1.json' }
          ]
        }
      ]
    }
  }
}]
