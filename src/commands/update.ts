import {
  planUpdate,
  runUpdate,
  type UpdatePlan,
  type UpdateResult,
} from '../core/update.js'

export interface UpdateCommandOptions {
  repoPath: string
  assetsPath: string
  dryRun: boolean
  force: boolean
}

export async function executeUpdate(
  options: UpdateCommandOptions,
): Promise<UpdatePlan | UpdateResult> {
  return options.dryRun
    ? planUpdate(options.repoPath, options.assetsPath)
    : runUpdate(options)
}
