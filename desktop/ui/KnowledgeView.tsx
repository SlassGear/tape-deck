import React, { useMemo, useState } from 'react';
import {
  ArrowRight,
  BookOpen,
  CheckCircle2,
  ExternalLink,
  Layers,
  Music2,
  ShieldCheck,
  SlidersHorizontal,
  Sparkles,
  Terminal,
  Users,
} from 'lucide-react';
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  QuietDisclosure,
  SegmentedTabs,
} from './components/ui';
import { pickLocalized } from './i18n';
import type {
  KnowledgePayload,
  Locale,
  LocalizedList,
  LocalizedText,
  StudioMode,
} from './types';

export interface KnowledgeViewProps {
  knowledge?: KnowledgePayload;
  locale: Locale;
  t: (key: string, vars?: Record<string, string | number>) => string;
  onSelectStoryMode: (mode: StudioMode, presetId?: string) => void;
  onOpenExternal: (url: string) => void;
}

type KnowledgeTab = 'stories' | 'params' | 'theory' | 'sources';
type ParamTierFilter = 'all' | 'core' | 'advanced';

function pickLocalizedList(list: LocalizedList | undefined, locale: Locale): string[] {
  if (!list) return [];
  return list[locale] || list.en || list['zh-CN'] || [];
}

function renderTextOrLocalized(val: string | LocalizedText | undefined, locale: Locale): string {
  if (!val) return '';
  return typeof val === 'string' ? val : pickLocalized(val, locale);
}

export function KnowledgeView({
  knowledge,
  locale,
  t,
  onSelectStoryMode,
  onOpenExternal,
}: KnowledgeViewProps): React.ReactElement {
  const [activeTab, setActiveTab] = useState<KnowledgeTab>('stories');
  const [paramFilter, setParamFilter] = useState<ParamTierFilter>('core');

  const quickStart = knowledge?.quick_start || [];
  const userStories = knowledge?.user_stories || [];
  const aceParams = knowledge?.ace_params || [];
  const modesGuide = knowledge?.modes_guide || [];
  const structureGuide = knowledge?.structure_guide || [];
  const qaRules = knowledge?.qa_rules || [];
  const sources = knowledge?.sources || [];

  const filteredParams = useMemo(() => {
    if (paramFilter === 'core') return aceParams.filter((p) => p.beginner_visible);
    if (paramFilter === 'advanced') return aceParams.filter((p) => !p.beginner_visible);
    return aceParams;
  }, [aceParams, paramFilter]);

  return (
    <div className="flex-1 overflow-y-auto px-5 py-5" data-testid="knowledge-view">
      <div className="mx-auto max-w-6xl space-y-5">
        {/* Page Header + Segmented Navigation */}
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="space-y-1">
            <div className="flex flex-wrap items-center gap-2">
              <BookOpen className="h-5 w-5 text-foreground" />
              <h1 className="text-lg font-bold tracking-tight text-foreground">
                {t('knowledge.title')}
              </h1>
            </div>
            <p className="text-xs leading-relaxed text-muted-foreground">
              {t('knowledge.subtitle')}
            </p>
          </div>

          <SegmentedTabs<KnowledgeTab>
            value={activeTab}
            onValueChange={setActiveTab}
            items={[
              {
                value: 'stories',
                label: (
                  <span className="inline-flex items-center gap-1.5">
                    <Users className="h-3.5 w-3.5" />
                    {t('knowledge.tabStories')}
                  </span>
                ),
                testId: 'knowledge-tab-stories',
              },
              {
                value: 'params',
                label: (
                  <span className="inline-flex items-center gap-1.5">
                    <SlidersHorizontal className="h-3.5 w-3.5" />
                    {t('knowledge.tabParams')}
                  </span>
                ),
                testId: 'knowledge-tab-params',
              },
              {
                value: 'theory',
                label: (
                  <span className="inline-flex items-center gap-1.5">
                    <Music2 className="h-3.5 w-3.5" />
                    {t('knowledge.tabTheory')}
                  </span>
                ),
                testId: 'knowledge-tab-theory',
              },
              {
                value: 'sources',
                label: (
                  <span className="inline-flex items-center gap-1.5">
                    <ShieldCheck className="h-3.5 w-3.5" />
                    {t('knowledge.tabSources')}
                  </span>
                ),
                testId: 'knowledge-tab-sources',
              },
            ]}
          />
        </div>

        {!knowledge && (
          <Card>
            <CardContent className="p-5 text-xs text-muted-foreground">
              {t('knowledge.loadingFallback')}
            </CardContent>
          </Card>
        )}

        {/* TAB 1: Quick Start & User Stories */}
        {activeTab === 'stories' && (
          <div className="space-y-4" data-testid="knowledge-panel-stories">
            {/* Quick Start Steps folded by default so interactive User Stories lead above the fold */}
            {quickStart.length > 0 && (
              <QuietDisclosure
                persistId="knowledge-quick-route"
                title={
                  <span className="inline-flex items-center gap-1.5">
                    <Sparkles className="h-3.5 w-3.5 text-muted-foreground" />
                    <span>{t('knowledge.quickRoute')}</span>
                  </span>
                }
                note={t('knowledge.quickStartDesc')}
                defaultOpen={false}
                testId="knowledge-quick-route-disclosure"
              >
                <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
                  {quickStart.map((item) => (
                    <div
                      key={item.step}
                      className="flex flex-col justify-between rounded-xl border border-border bg-muted/30 p-3.5"
                    >
                      <div className="space-y-1.5">
                        <div className="flex items-center justify-between gap-2">
                          <Badge variant="secondary" className="font-mono text-[11px]">
                            STEP {item.step}
                          </Badge>
                          {item.audience && (
                            <Badge variant="outline" className="text-[11px] capitalize">
                              {item.audience}
                            </Badge>
                          )}
                        </div>
                        <h4 className="text-xs font-semibold text-foreground">
                          {pickLocalized(item.title, locale)}
                        </h4>
                        <p className="text-xs leading-relaxed text-muted-foreground">
                          {pickLocalized(item.summary, locale)}
                        </p>
                      </div>
                    </div>
                  ))}
                </div>
              </QuietDisclosure>
            )}

            {/* Interactive User Story Cards (immediately above the fold) */}
            <div className="space-y-3">
              <div>
                <h2 className="text-sm font-semibold text-foreground">
                  {t('knowledge.userStoriesTitle')}
                </h2>
                <p className="mt-0.5 text-xs text-muted-foreground">
                  {t('knowledge.userStoriesDesc')}
                </p>
              </div>

              <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                {userStories.map((story) => {
                  const isSimple = story.recommended_mode === 'simple';
                  const stepsList = pickLocalizedList(story.steps, locale);
                  return (
                    <Card
                      key={story.id}
                      data-testid={`knowledge-story-${story.id}`}
                      className="flex flex-col justify-between"
                    >
                      <CardHeader className="pb-3">
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <div className="flex items-center gap-2">
                            <Badge variant="outline" className="font-mono text-[11px]">
                              {story.id}
                            </Badge>
                            <Badge variant={isSimple ? 'success' : 'secondary'}>
                              {t('knowledge.bestIn', { mode: t(`mode.${story.recommended_mode}`) })}
                            </Badge>
                          </div>
                          {story.preset_id && (
                            <span className="font-mono text-[11px] text-muted-foreground">
                              {story.preset_id}
                            </span>
                          )}
                        </div>
                        <CardTitle className="pt-1 text-sm">
                          {pickLocalized(story.persona, locale)}
                        </CardTitle>
                        <CardDescription>{pickLocalized(story.goal, locale)}</CardDescription>
                      </CardHeader>

                      <CardContent className="flex flex-1 flex-col justify-between space-y-4">
                        <ol className="space-y-1.5 text-xs text-muted-foreground">
                          {stepsList.map((stepText, idx) => (
                            <li key={idx} className="flex items-start gap-2">
                              <span className="mt-0.5 flex h-4 w-4 shrink-0 items-center justify-center rounded-full bg-secondary font-mono text-[11px] font-semibold text-secondary-foreground">
                                {idx + 1}
                              </span>
                              <span className="leading-relaxed">{stepText}</span>
                            </li>
                          ))}
                        </ol>

                        <div className="pt-1">
                          <Button
                            variant={isSimple ? 'default' : 'outline'}
                            size="sm"
                            data-testid={`btn-story-${story.id}`}
                            onClick={() =>
                              onSelectStoryMode(
                                story.recommended_mode,
                                story.preset_id || undefined,
                              )
                            }
                            className="w-full justify-between"
                          >
                            <span>{t('knowledge.tryStory')}</span>
                            <ArrowRight className="h-3.5 w-3.5" />
                          </Button>
                        </div>
                      </CardContent>
                    </Card>
                  );
                })}
              </div>
            </div>
          </div>
        )}

        {/* TAB 2: Official ACE-V1-Flash Parameter Manual */}
        {activeTab === 'params' && (
          <Card data-testid="knowledge-panel-params">
            <CardHeader className="pb-4">
              <div className="flex flex-wrap items-start justify-between gap-3">
                <div className="space-y-1">
                  <CardTitle className="text-sm">{t('knowledge.paramsTitle')}</CardTitle>
                  <CardDescription>{t('knowledge.paramsDesc')}</CardDescription>
                </div>
                <div className="flex items-center gap-1.5">
                  <Button
                    variant={paramFilter === 'all' ? 'default' : 'outline'}
                    size="xs"
                    onClick={() => setParamFilter('all')}
                  >
                    {locale === 'zh-CN' ? '全部' : 'All'} ({aceParams.length})
                  </Button>
                  <Button
                    variant={paramFilter === 'core' ? 'default' : 'outline'}
                    size="xs"
                    onClick={() => setParamFilter('core')}
                  >
                    {t('knowledge.tierCore')} (
                    {aceParams.filter((p) => p.beginner_visible).length})
                  </Button>
                  <Button
                    variant={paramFilter === 'advanced' ? 'default' : 'outline'}
                    size="xs"
                    onClick={() => setParamFilter('advanced')}
                  >
                    {t('knowledge.tierAdvanced')} (
                    {aceParams.filter((p) => !p.beginner_visible).length})
                  </Button>
                </div>
              </div>
            </CardHeader>

            <CardContent className="space-y-3">
              <div className="overflow-x-auto rounded-lg border border-border">
                <table className="w-full border-collapse text-left text-xs">
                  <thead>
                    <tr className="border-b border-border bg-muted/50 text-[11px] font-semibold text-muted-foreground">
                      <th className="px-3.5 py-2.5">{t('knowledge.paramColName')}</th>
                      <th className="px-3.5 py-2.5">{t('knowledge.paramColDefault')}</th>
                      <th className="px-3.5 py-2.5">{t('knowledge.paramColTier')}</th>
                      <th className="px-3.5 py-2.5">{t('knowledge.paramColDesc')}</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-border">
                    {filteredParams.map((param) => (
                      <tr
                        key={param.key}
                        className="align-top transition-colors hover:bg-muted/30"
                      >
                        <td className="px-3.5 py-3 whitespace-nowrap">
                          <div className="font-mono text-xs font-semibold text-foreground">
                            {param.key}
                          </div>
                          <div className="mt-0.5 text-[11px] text-muted-foreground">
                            {pickLocalized(param.label, locale)}
                          </div>
                        </td>
                        <td className="px-3.5 py-3">
                          <div className="font-mono text-[11px] font-medium text-foreground">
                            {renderTextOrLocalized(param.default_val, locale)}
                          </div>
                          <div className="mt-0.5 font-mono text-[11px] text-muted-foreground">
                            {renderTextOrLocalized(param.range, locale)}
                          </div>
                        </td>
                        <td className="px-3.5 py-3 whitespace-nowrap">
                          <Badge
                            variant={param.beginner_visible ? 'success' : 'secondary'}
                          >
                            {param.beginner_visible
                              ? t('knowledge.tierCore')
                              : t('knowledge.tierAdvanced')}
                          </Badge>
                        </td>
                        <td className="px-3.5 py-3 space-y-1.5 min-w-[260px]">
                          <p className="leading-relaxed text-foreground">
                            {pickLocalized(param.effect, locale)}
                          </p>
                          <p className="text-[11px] leading-relaxed text-muted-foreground">
                            {pickLocalized(param.tip, locale)}
                          </p>
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </CardContent>
          </Card>
        )}

        {/* TAB 3: Modal Harmony & Song Structure Reference */}
        {activeTab === 'theory' && (
          <div className="space-y-6" data-testid="knowledge-panel-theory">
            {/* 7 Musical Modes Matrix */}
            <Card>
              <CardHeader className="pb-4">
                <CardTitle className="flex items-center gap-2 text-sm">
                  <Music2 className="h-4 w-4" />
                  <span>{t('knowledge.modesTitle')}</span>
                </CardTitle>
                <CardDescription>{t('knowledge.modesDesc')}</CardDescription>
              </CardHeader>
              <CardContent>
                <div className="grid grid-cols-1 gap-3 md:grid-cols-2 lg:grid-cols-3">
                  {modesGuide.map((mode) => (
                    <div
                      key={mode.key}
                      className="flex flex-col justify-between space-y-2.5 rounded-xl border border-border bg-muted/25 p-3.5"
                    >
                      <div className="space-y-1.5">
                        <div className="flex items-center justify-between gap-2">
                          <h4 className="text-xs font-semibold text-foreground">
                            {pickLocalized(mode.name, locale)}
                          </h4>
                          <Badge variant="outline" className="font-mono text-[11px]">
                            {mode.formula}
                          </Badge>
                        </div>
                        <p className="text-xs leading-relaxed text-foreground/90">
                          {pickLocalized(mode.mood, locale)}
                        </p>
                        <p className="text-[11px] leading-relaxed text-muted-foreground">
                          {pickLocalized(mode.genres, locale)}
                        </p>
                      </div>
                      <div className="rounded-md bg-background/80 px-2.5 py-1.5 font-mono text-[11px] text-muted-foreground">
                        {mode.prompt_tip}
                      </div>
                    </div>
                  ))}
                </div>
              </CardContent>
            </Card>

            {/* Song Structure & Duration Guide */}
            <Card>
              <CardHeader className="pb-4">
                <CardTitle className="flex items-center gap-2 text-sm">
                  <Layers className="h-4 w-4" />
                  <span>{t('knowledge.structureTitle')}</span>
                </CardTitle>
                <CardDescription>{t('knowledge.structureDesc')}</CardDescription>
              </CardHeader>
              <CardContent>
                <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                  {structureGuide.map((item) => (
                    <div
                      key={item.id}
                      className="space-y-2 rounded-xl border border-border bg-muted/25 p-4"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <h4 className="text-xs font-semibold text-foreground">
                          {pickLocalized(item.name, locale)}
                        </h4>
                        <div className="flex items-center gap-1.5">
                          <Badge variant="secondary" className="font-mono text-[11px]">
                            {item.duration}
                          </Badge>
                          <Badge variant="outline" className="font-mono text-[11px]">
                            {item.sections} {locale === 'zh-CN' ? '段' : 'sec'}
                          </Badge>
                        </div>
                      </div>
                      <div className="rounded-md border border-border/70 bg-background px-2.5 py-1.5 font-mono text-[11px] text-foreground">
                        {item.flow}
                      </div>
                      <p className="text-xs leading-relaxed text-muted-foreground">
                        {pickLocalized(item.best_for, locale)}
                      </p>
                    </div>
                  ))}
                </div>
              </CardContent>
            </Card>
          </div>
        )}

        {/* TAB 4: Primary Sources & Folded Developer CLI / QA Gates */}
        {activeTab === 'sources' && (
          <div className="space-y-4" data-testid="knowledge-panel-sources">
            {/* Original Citation Links */}
            <Card>
              <CardHeader className="pb-4">
                <CardTitle className="flex items-center gap-2 text-sm">
                  <ExternalLink className="h-4 w-4" />
                  <span>{t('knowledge.sourcesTitle')}</span>
                </CardTitle>
                <CardDescription>{t('knowledge.sourcesDesc')}</CardDescription>
              </CardHeader>
              <CardContent>
                <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                  {sources.map((src) => (
                    <div
                      key={src.id}
                      className="flex flex-col justify-between gap-3 rounded-xl border border-border bg-muted/25 p-3.5"
                    >
                      <div className="space-y-1.5">
                        <div className="flex items-center justify-between gap-2">
                          {src.category && (
                            <Badge variant="secondary" className="text-[11px] uppercase">
                              {src.category}
                            </Badge>
                          )}
                          <Button
                            variant="ghost"
                            size="xs"
                            data-testid={`btn-source-${src.id}`}
                            onClick={() => onOpenExternal(src.url)}
                          >
                            <span>{t('knowledge.openLink')}</span>
                            <ExternalLink className="h-3 w-3" />
                          </Button>
                        </div>
                        <h4 className="text-xs font-semibold text-foreground">{src.title}</h4>
                        <p className="text-xs leading-relaxed text-muted-foreground">
                          {pickLocalized(src.takeaway, locale)}
                        </p>
                      </div>
                      <div className="truncate font-mono text-[11px] text-muted-foreground">
                        {src.url}
                      </div>
                    </div>
                  ))}
                </div>
              </CardContent>
            </Card>

            {/* Developer CLI & Hard QA Gate Commands (collapsed by default) */}
            {qaRules.length > 0 && (
              <QuietDisclosure
                persistId="knowledge-cli-gates"
                title={
                  <span className="inline-flex items-center gap-1.5">
                    <ShieldCheck className="h-3.5 w-3.5 text-muted-foreground" />
                    <span>{t('knowledge.cliGates')}</span>
                  </span>
                }
                note={t('knowledge.qaDesc')}
                defaultOpen={false}
                testId="knowledge-cli-gates-disclosure"
              >
                <div className="space-y-3">
                  {qaRules.map((rule) => (
                    <div
                      key={rule.id}
                      className="space-y-2 rounded-xl border border-border bg-muted/25 p-3.5"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-2">
                          <Badge variant="outline" className="font-mono text-[11px]">
                            {rule.id}
                          </Badge>
                          <h4 className="text-xs font-semibold text-foreground">
                            {pickLocalized(rule.title, locale)}
                          </h4>
                        </div>
                        <Badge variant="success" className="font-mono text-[11px]">
                          <CheckCircle2 className="h-3 w-3" />
                          <span>{rule.threshold}</span>
                        </Badge>
                      </div>
                      <p className="text-xs leading-relaxed text-muted-foreground">
                        {pickLocalized(rule.detail, locale)}
                      </p>
                      <div className="flex items-center gap-2 rounded-md border border-border/70 bg-background px-3 py-1.5 font-mono text-[11px] text-foreground">
                        <Terminal className="h-3.5 w-3.5 shrink-0 text-muted-foreground" />
                        <code className="overflow-x-auto whitespace-nowrap">{rule.command}</code>
                      </div>
                    </div>
                  ))}
                </div>
              </QuietDisclosure>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
