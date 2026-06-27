import path from 'node:path'
import { validateAssetCatalog } from '../core/catalog.js'

const report = await validateAssetCatalog(path.resolve('assets'))
if (!report.ok) {
  report.issues.forEach((issue) => console.error(issue))
  process.exitCode = 1
} else {
  console.log('SciML-ECC asset catalog is valid.')
}
