import React, { useMemo, useState } from 'react';
import {
  ArrowRight,
  BarChart3,
  BookOpen,
  CheckCircle2,
  Cpu,
  ExternalLink,
  Info,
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
  cn,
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

function asRecord(val: unknown): Record<string, unknown> | null {
  return val && typeof val === 'object' && !Array.isArray(val)
    ? (val as Record<string, unknown>)
    : null;
}

function pickBilingual(
  obj: Record<string, unknown> | null | undefined,
  locale: Locale,
  zhKey: string,
  enKey: string,
  localizedKey?: string,
): string {
  if (!obj) return '';
  if (localizedKey && obj[localizedKey]) {
    const loc = obj[localizedKey];
    if (typeof loc === 'string') return loc;
    const rec = asRecord(loc);
    if (rec) {
      const hit = rec[locale] ?? rec.en ?? rec['zh-CN'];
      if (typeof hit === 'string') return hit;
    }
  }
  const primary = locale === 'zh-CN' ? obj[zhKey] : obj[enKey];
  const fallback = locale === 'zh-CN' ? obj[enKey] : obj[zhKey];
  if (typeof primary === 'string' && primary.trim()) return primary;
  if (typeof fallback === 'string' && fallback.trim()) return fallback;
  return '';
}

function fmtBenchNum(val: unknown, suffix = '', digits = 1): string {
  if (typeof val === 'string' && val.trim()) return val;
  if (typeof val === 'number' && Number.isFinite(val)) {
    return `${val.toFixed(digits)}${suffix}`;
  }
  return '—';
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
  const qaBenchmarks = knowledge?.qa_benchmarks;
  const sources = knowledge?.sources || [];

  const domainSpecsList = useMemo(() => {
    const raw = qaBenchmarks?.domain_threshold_specs;
    if (!raw) return [];
    const order = ['standard_music', 'chiptune_hardware', 'film_sfx'];
    const keys = [
      ...order.filter((k) => k in raw),
      ...Object.keys(raw).filter((k) => !order.includes(k)),
    ];
    return keys
      .map((domainKey) => {
        const entry = raw[domainKey];
        if (Array.isArray(entry)) {
          return {
            domainKey,
            title:
              domainKey === 'standard_music' ||
              domainKey === 'chiptune_hardware' ||
              domainKey === 'film_sfx'
                ? t(`qa.domain.${domainKey}`)
                : domainKey,
            rubric: '',
            metrics: entry,
          };
        }
        const rec = asRecord(entry);
        if (!rec) return null;
        const metricsArr = Array.isArray(rec.metrics)
          ? (rec.metrics as Array<Record<string, unknown>>)
          : [];
        const title =
          pickBilingual(rec, locale, 'title_zh', 'title_en', 'title') ||
          (domainKey === 'standard_music' ||
          domainKey === 'chiptune_hardware' ||
          domainKey === 'film_sfx'
            ? t(`qa.domain.${domainKey}`)
            : domainKey);
        const rubric = pickBilingual(rec, locale, 'rubric_zh', 'rubric_en', 'rubric');
        return { domainKey, title, rubric, metrics: metricsArr };
      })
      .filter((x): x is NonNullable<typeof x> => Boolean(x && x.metrics.length > 0));
  }, [qaBenchmarks, locale, t]);

  const chiptuneBaselines = qaBenchmarks?.chiptune_hardware_baselines || [];
  const abcCorpusRef = asRecord(qaBenchmarks?.abc_corpus_reference);
  const abcCorpusMetrics = asRecord(abcCorpusRef?.metrics);
  const abcCorpusExamples = Array.isArray(abcCorpusRef?.examples)
    ? (abcCorpusRef.examples as Array<Record<string, unknown>>)
    : [];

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

        {/* TAB 4: Primary Sources, Empirical QA Benchmarks & Folded Developer CLI / QA Gates */}
        {activeTab === 'sources' && (
          <div className="space-y-4" data-testid="knowledge-panel-sources">
            {/* V8.7 Empirical QA Benchmarks & 3-Domain Standards */}
            {qaBenchmarks &&
              (domainSpecsList.length > 0 ||
                chiptuneBaselines.length > 0 ||
                Boolean(abcCorpusRef)) && (
                <Card data-testid="knowledge-qa-benchmarks">
                  <CardHeader className="pb-4">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <CardTitle className="flex items-center gap-2 text-sm">
                        <BarChart3 className="h-4 w-4 shrink-0 text-action-text" />
                        <span>{t('knowledge.benchmarks.title')}</span>
                      </CardTitle>
                      {qaBenchmarks.version && (
                        <Badge variant="outline" className="font-mono text-[11px]">
                          v{qaBenchmarks.version}
                        </Badge>
                      )}
                    </div>
                    <CardDescription>{t('knowledge.benchmarks.desc')}</CardDescription>
                  </CardHeader>

                  <CardContent className="space-y-5">
                    {/* 1. 3-Domain Threshold Reference Tables */}
                    {domainSpecsList.length > 0 && (
                      <div className="space-y-3">
                        <h3 className="text-xs font-semibold text-foreground">
                          {t('knowledge.benchmarks.domainsTitle')}
                        </h3>
                        <div className="space-y-3">
                          {domainSpecsList.map((dom) => (
                            <div
                              key={dom.domainKey}
                              data-testid={`knowledge-domain-spec-${dom.domainKey}`}
                              className="overflow-hidden rounded-lg border border-border bg-card"
                            >
                              <div className="flex flex-wrap items-baseline justify-between gap-2 border-b border-border bg-muted/50 px-3 py-2">
                                <span className="text-xs font-semibold text-foreground">
                                  {dom.title}
                                </span>
                                {dom.rubric && (
                                  <span className="text-[11px] text-muted-foreground">
                                    {dom.rubric}
                                  </span>
                                )}
                              </div>
                              <div className="overflow-x-auto">
                                <table className="w-full border-collapse text-left text-xs">
                                  <thead>
                                    <tr className="border-b border-border bg-muted/30 text-[11px] font-semibold text-muted-foreground">
                                      <th className="px-3 py-2">
                                        {t('knowledge.benchmarks.colMetric')}
                                      </th>
                                      <th className="px-3 py-2">
                                        {t('knowledge.benchmarks.colThreshold')}
                                      </th>
                                      <th className="px-3 py-2">
                                        {t('knowledge.benchmarks.colReference')}
                                      </th>
                                      <th className="px-3 py-2 text-right">
                                        {t('knowledge.benchmarks.colTier')}
                                      </th>
                                    </tr>
                                  </thead>
                                  <tbody className="divide-y divide-border">
                                    {dom.metrics.map((row, idx) => {
                                      const id = String(row.id || idx);
                                      const metricLabel =
                                        pickBilingual(row, locale, 'label_zh', 'label_en', 'label') ||
                                        pickBilingual(
                                          row,
                                          locale,
                                          'metric_zh',
                                          'metric_en',
                                          'metric',
                                        ) ||
                                        id;
                                      const thresholdLabel =
                                        pickBilingual(
                                          row,
                                          locale,
                                          'threshold_zh',
                                          'threshold_en',
                                          'threshold',
                                        ) ||
                                        pickBilingual(
                                          row,
                                          locale,
                                          'threshold_text_zh',
                                          'threshold_text_en',
                                        );
                                      const refLabel = pickBilingual(
                                        row,
                                        locale,
                                        'reference_zh',
                                        'reference_en',
                                        'reference',
                                      );
                                      const sev = String(row.severity || '').toLowerCase();
                                      const isAdvisory =
                                        Boolean(row.is_advisory) ||
                                        sev === 'advisory' ||
                                        sev === 'advisory_warning' ||
                                        sev === 'warning';
                                      return (
                                        <tr
                                          key={id}
                                          className="align-top transition-colors hover:bg-muted/25"
                                        >
                                          <td className="px-3 py-2 font-medium text-foreground whitespace-nowrap">
                                            {metricLabel}
                                          </td>
                                          <td className="px-3 py-2 font-mono text-[11px] text-foreground">
                                            {thresholdLabel || '—'}
                                          </td>
                                          <td className="px-3 py-2 font-mono text-[11px] text-muted-foreground">
                                            {refLabel || '—'}
                                          </td>
                                          <td className="px-3 py-2 text-right whitespace-nowrap">
                                            <span
                                              className={cn(
                                                'inline-flex items-center rounded border px-1.5 py-0.5 text-[10px] font-semibold leading-none',
                                                isAdvisory
                                                  ? 'border-amber-600/40 bg-amber-50 text-amber-900 dark:border-amber-400/40 dark:bg-amber-950/60 dark:text-amber-200'
                                                  : 'border-border bg-secondary text-secondary-foreground',
                                              )}
                                            >
                                              {isAdvisory
                                                ? t('knowledge.benchmarks.tierAdvisory')
                                                : t('knowledge.benchmarks.tierHard')}
                                            </span>
                                          </td>
                                        </tr>
                                      );
                                    })}
                                  </tbody>
                                </table>
                              </div>
                            </div>
                          ))}
                        </div>
                      </div>
                    )}

                    {/* 2. 1990 NES 2A03 vs AI vs True 5-ch NES 2A03 Empirical Table */}
                    {chiptuneBaselines.length > 0 && (
                      <div className="space-y-2" data-testid="knowledge-nes-baselines-table">
                        <div className="space-y-0.5">
                          <h3 className="flex items-center gap-1.5 text-xs font-semibold text-foreground">
                            <Cpu className="h-3.5 w-3.5 shrink-0 text-action-text" />
                            <span>{t('knowledge.benchmarks.nesTableTitle')}</span>
                          </h3>
                          <p className="text-[11px] text-muted-foreground">
                            {t('knowledge.benchmarks.nesTableNote')}
                          </p>
                        </div>
                        <div className="overflow-x-auto rounded-lg border border-border bg-card">
                          <table className="w-full border-collapse text-left text-xs">
                            <thead>
                              <tr className="border-b border-border bg-muted/50 text-[11px] font-semibold text-muted-foreground">
                                <th className="px-3 py-2">
                                  {t('knowledge.benchmarks.colSample')}
                                </th>
                                <th className="px-2.5 py-2 text-right font-mono">
                                  {t('knowledge.benchmarks.colSide')}
                                </th>
                                <th className="px-2.5 py-2 text-right font-mono">
                                  {t('knowledge.benchmarks.colSub')}
                                </th>
                                <th className="px-2.5 py-2 text-right font-mono">
                                  {t('knowledge.benchmarks.colKick')}
                                </th>
                                <th className="px-2.5 py-2 text-right font-mono">
                                  {t('knowledge.benchmarks.colBass')}
                                </th>
                                <th className="px-2.5 py-2 text-right font-mono">
                                  {t('knowledge.benchmarks.colSpike')}
                                </th>
                                <th className="px-2.5 py-2 text-right font-mono">
                                  {t('knowledge.benchmarks.colLfsr')}
                                </th>
                                <th className="px-3 py-2 text-right">
                                  {t('knowledge.benchmarks.colVerdict')}
                                </th>
                              </tr>
                            </thead>
                            <tbody className="divide-y divide-border">
                              {chiptuneBaselines.map((row, idx) => {
                                const id = String(row.id || idx);
                                const label =
                                  pickBilingual(row, locale, 'label_zh', 'label_en', 'label') ||
                                  String(row.sample || row.name || id);
                                const verdict =
                                  pickBilingual(row, locale, 'verdict_zh', 'verdict_en', 'verdict') ||
                                  (typeof row.score === 'number' && typeof row.grade === 'string'
                                    ? `${row.score.toFixed(1)} ${row.grade}`
                                    : '—');
                                const status = String(row.status || '').toLowerCase();
                                const isFail = status === 'fail' || row.passed === false;
                                const isWarn = !isFail && status === 'warning';
                                const verdictBadgeClass = isFail
                                  ? 'border-red-600/50 bg-red-50 text-red-900 dark:border-red-400/50 dark:bg-red-950/60 dark:text-red-200'
                                  : isWarn
                                    ? 'border-amber-600/40 bg-amber-50 text-amber-900 dark:border-amber-400/40 dark:bg-amber-950/60 dark:text-amber-200'
                                    : 'border-emerald-600/40 bg-emerald-50 text-emerald-900 dark:border-emerald-500/40 dark:bg-emerald-950/50 dark:text-emerald-200';
                                return (
                                  <tr
                                    key={id}
                                    className="align-middle transition-colors hover:bg-muted/25"
                                  >
                                    <td className="px-3 py-2 font-medium text-foreground">
                                      {label}
                                    </td>
                                    <td className="px-2.5 py-2 text-right font-mono text-[11px] tabular-nums text-foreground">
                                      {fmtBenchNum(row.side_ratio ?? row.side_mid, '', 3)}
                                    </td>
                                    <td className="px-2.5 py-2 text-right font-mono text-[11px] tabular-nums text-foreground">
                                      {fmtBenchNum(row.sub_20_75_pct ?? row.sub_20_75, '%', 1)}
                                    </td>
                                    <td className="px-2.5 py-2 text-right font-mono text-[11px] tabular-nums text-foreground">
                                      {fmtBenchNum(row.kick_35_95_pct ?? row.kick_35_95, '%', 1)}
                                    </td>
                                    <td className="px-2.5 py-2 text-right font-mono text-[11px] tabular-nums text-foreground">
                                      {fmtBenchNum(
                                        row.tri_95_250_pct ?? row.bass_95_250_pct,
                                        '%',
                                        1,
                                      )}
                                    </td>
                                    <td className="px-2.5 py-2 text-right font-mono text-[11px] tabular-nums text-foreground">
                                      {fmtBenchNum(row.kick_spike, '', 3)}
                                    </td>
                                    <td className="px-2.5 py-2 text-right font-mono text-[11px] tabular-nums text-foreground">
                                      {fmtBenchNum(row.hf_sfm_burst ?? row.sfm_burst, '', 3)}
                                    </td>
                                    <td className="px-3 py-2 text-right whitespace-nowrap">
                                      <span
                                        className={cn(
                                          'inline-flex items-center rounded border px-1.5 py-0.5 font-mono text-[10px] font-semibold leading-none',
                                          verdictBadgeClass,
                                        )}
                                      >
                                        {verdict}
                                      </span>
                                    </td>
                                  </tr>
                                );
                              })}
                            </tbody>
                          </table>
                        </div>
                      </div>
                    )}

                    {/* 3. ABC Anti-Monotony 45-Track Corpus Reference Strip */}
                    {abcCorpusRef && (
                      <div
                        data-testid="knowledge-abc-corpus-ref"
                        className="space-y-3 rounded-xl border border-amber-600/40 bg-amber-50/45 p-3.5 dark:border-amber-400/35 dark:bg-amber-950/25"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <h3 className="flex items-center gap-1.5 text-xs font-semibold text-foreground">
                            <Info className="h-3.5 w-3.5 shrink-0 text-amber-800 dark:text-amber-300" />
                            <span>
                              {pickBilingual(abcCorpusRef, locale, 'title_zh', 'title_en', 'title') ||
                                t('knowledge.benchmarks.abcTitle')}
                            </span>
                          </h3>
                          <span className="inline-flex items-center rounded border border-amber-600/45 bg-amber-100/90 px-2 py-0.5 text-[10px] font-semibold text-amber-950 dark:border-amber-400/45 dark:bg-amber-950/75 dark:text-amber-200">
                            {t('knowledge.benchmarks.abcPolicyBadge')}
                          </span>
                        </div>

                        <p className="text-xs leading-relaxed text-foreground/90">
                          {pickBilingual(
                            abcCorpusRef,
                            locale,
                            'summary_zh',
                            'summary_en',
                            'summary',
                          ) || t('knowledge.benchmarks.abcPolicyNote')}
                        </p>

                        {/* Key Median Metrics Grid (all 4 ABC metrics + p10/p25/p75 quantiles) */}
                        <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 lg:grid-cols-4">
                          {(() => {
                            const chordsM = asRecord(abcCorpusMetrics?.unique_chords);
                            const barsM = asRecord(abcCorpusMetrics?.unique_bar_ratio);
                            const restM = asRecord(abcCorpusMetrics?.dead_air_rest_ratio);
                            const repM = asRecord(abcCorpusMetrics?.max_2bar_loop_repeats);
                            const fmtQ = (m: Record<string, unknown> | null, suffix = '') => {
                              if (!m) return '';
                              const parts: string[] = [];
                              if (m.p10 !== undefined) parts.push(`p10 ${m.p10}${suffix}`);
                              if (m.p25 !== undefined) parts.push(`p25 ${m.p25}${suffix}`);
                              if (m.p75 !== undefined) parts.push(`p75 ${m.p75}${suffix}`);
                              if (m.p90 !== undefined) parts.push(`p90 ${m.p90}${suffix}`);
                              return parts.join(' · ');
                            };
                            const cards = [
                              {
                                id: 'unique_chords',
                                label:
                                  pickBilingual(chordsM, locale, 'label_zh', 'label_en') ||
                                  t('knowledge.benchmarks.abcUniqueChords'),
                                median:
                                  chordsM?.median !== undefined ? `${chordsM.median}` : '5',
                                quantiles: fmtQ(chordsM),
                                threshold:
                                  pickBilingual(chordsM, locale, 'threshold_zh', 'threshold_en') ||
                                  (locale === 'zh-CN' ? '提醒 ≥ 2 种' : 'Advisory ≥ 2'),
                              },
                              {
                                id: 'unique_bar_ratio',
                                label:
                                  pickBilingual(barsM, locale, 'label_zh', 'label_en') ||
                                  t('knowledge.benchmarks.abcUniqueBars'),
                                median:
                                  barsM?.median !== undefined ? `${barsM.median}%` : '64.4%',
                                quantiles: fmtQ(barsM, '%'),
                                threshold:
                                  pickBilingual(barsM, locale, 'threshold_zh', 'threshold_en') ||
                                  (locale === 'zh-CN'
                                    ? '提醒 ≥ 35%（循环 ≥ 25%）'
                                    : 'Advisory ≥ 35% (≥ 25% loop)'),
                              },
                              {
                                id: 'dead_air_rest_ratio',
                                label:
                                  pickBilingual(restM, locale, 'label_zh', 'label_en') ||
                                  t('knowledge.benchmarks.abcDeadAir'),
                                median:
                                  restM?.median !== undefined ? `${restM.median}%` : '7.5%',
                                quantiles: fmtQ(restM, '%'),
                                threshold:
                                  pickBilingual(restM, locale, 'threshold_zh', 'threshold_en') ||
                                  (locale === 'zh-CN' ? '提醒 ≤ 25%' : 'Advisory ≤ 25%'),
                              },
                              {
                                id: 'max_2bar_loop_repeats',
                                label:
                                  pickBilingual(repM, locale, 'label_zh', 'label_en') ||
                                  (locale === 'zh-CN' ? '同2小节最高重复' : 'Max 2-Bar Repeats'),
                                median:
                                  repM?.median !== undefined ? `${repM.median}×` : '2×',
                                quantiles: fmtQ(repM, '×') || (locale === 'zh-CN' ? 'K1 2× · K2 5×' : 'K1 2× · K2 5×'),
                                threshold:
                                  pickBilingual(repM, locale, 'threshold_zh', 'threshold_en') ||
                                  (locale === 'zh-CN' ? '提醒 < 4×（循环 < 6×）' : 'Advisory < 4× (< 6× loop)'),
                              },
                            ];
                            return cards.map((card) => (
                              <div
                                key={card.id}
                                className="rounded-lg border border-border bg-card px-3 py-2"
                              >
                                <div className="text-[11px] font-medium text-muted-foreground">
                                  {card.label}
                                </div>
                                <div className="mt-0.5 font-mono text-sm font-bold tabular-nums text-foreground">
                                  {card.median}
                                </div>
                                {card.quantiles && (
                                  <div className="mt-0.5 font-mono text-[10px] text-muted-foreground">
                                    {card.quantiles}
                                  </div>
                                )}
                                <div className="mt-0.5 font-mono text-[10px] text-muted-foreground">
                                  {card.threshold}
                                </div>
                              </div>
                            ));
                          })()}
                        </div>

                        {/* K1 vs K2 Corpus Examples */}
                        {abcCorpusExamples.length > 0 && (
                          <div className="space-y-1.5 pt-0.5">
                            <div className="text-[11px] font-semibold text-foreground">
                              {t('knowledge.benchmarks.abcExamplesTitle')}
                            </div>
                            <div className="grid grid-cols-1 gap-2 md:grid-cols-2">
                              {abcCorpusExamples.map((ex, idx) => {
                                const exId = String(ex.id || idx);
                                const exLabel =
                                  pickBilingual(ex, locale, 'label_zh', 'label_en', 'label') ||
                                  exId;
                                const exSummary = pickBilingual(
                                  ex,
                                  locale,
                                  'summary_zh',
                                  'summary_en',
                                  'summary',
                                );
                                const isWarn = String(ex.status || '').toLowerCase() === 'warning';
                                return (
                                  <div
                                    key={exId}
                                    className="flex flex-col gap-1 rounded-lg border border-border bg-card px-3 py-2 text-xs"
                                  >
                                    <div className="flex items-center justify-between gap-2">
                                      <span className="font-semibold text-foreground">
                                        {exLabel}
                                      </span>
                                      <span
                                        className={cn(
                                          'shrink-0 rounded border px-1.5 py-0.5 font-mono text-[10px] font-semibold leading-none',
                                          isWarn
                                            ? 'border-amber-600/40 bg-amber-50 text-amber-900 dark:border-amber-400/40 dark:bg-amber-950/60 dark:text-amber-200'
                                            : 'border-emerald-600/40 bg-emerald-50 text-emerald-900 dark:border-emerald-500/40 dark:bg-emerald-950/50 dark:text-emerald-200',
                                        )}
                                      >
                                        {isWarn ? 'WARNING' : 'OK'}
                                      </span>
                                    </div>
                                    {exSummary && (
                                      <div className="font-mono text-[11px] text-muted-foreground">
                                        {exSummary}
                                      </div>
                                    )}
                                  </div>
                                );
                              })}
                            </div>
                          </div>
                        )}
                      </div>
                    )}
                  </CardContent>
                </Card>
              )}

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
