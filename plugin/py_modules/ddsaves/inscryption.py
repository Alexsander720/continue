"""Inscryption FullSerializer save: mode, permanent story history and Kaycee stats.

The game does not update currentScene in Kaycee's Mod (Ascension), so the scene in such a save is stale.
Names and enum values come only from the game's own assets (data/inscryption.json).
"""
from __future__ import annotations
import json
import math
from pathlib import Path
import re
import sys
sys.dont_write_bytecode=True
HERE=Path(__file__).resolve().parent
if __package__!='ddsaves':sys.path.insert(0,str(HERE.parent))
from ddsaves._common import localize, ui, empty, fact, finish, game_dirs, newest, num, proton_user, read_text

APPID=1092790
T=json.loads((HERE/'data/inscryption.json').read_text(encoding='utf-8'))
# Totals of Kaycee's Mod, from the game's own AscensionUnlocks and StarterDeckInfo assets: every challenge the
# selection screen offers, every starter deck, and AscensionUnlockSchedule.MAX_CHALLENGE_LEVEL (the last tier).
CHALLENGES=frozenset(c for tier in T['unlock_schedule'] for c in tier['challenges'])
STARTER_DECKS=frozenset(T['starter_decks'])
MAX_CHALLENGE_LEVEL=max(tier['index'] for tier in T['unlock_schedule'])

class _FullSerializer:
    """JSON plus actual $iref:N and unnamed vector components; preserves references."""
    def __init__(self,text):self.text=text;self.pos=0;self.decoder=json.JSONDecoder()
    def ws(self):
        while self.pos<len(self.text) and self.text[self.pos].isspace():self.pos+=1
    def value(self):
        self.ws()
        if self.pos>=len(self.text):raise ValueError('Truncated FullSerializer')
        c=self.text[self.pos]
        if self.text.startswith('$iref:',self.pos):
            m=re.match(r'\$iref:(\d+)',self.text[self.pos:])
            if m is None:raise ValueError('Invalid reference')
            self.pos+=len(m.group());return {'$ref':int(m.group(1))}
        if c=='{':
            self.pos+=1;out={};values=[];self.ws()
            while self.pos<len(self.text) and self.text[self.pos]!='}':
                if self.text[self.pos]=='"':
                    key,self.pos=self.decoder.raw_decode(self.text,self.pos);self.ws()
                    if self.text[self.pos]!=':':raise ValueError('Object key without colon')
                    self.pos+=1;out[key]=self.value()
                else:
                    v=self.value()
                    if not isinstance(v,(int,float)) or isinstance(v,bool):raise ValueError('Invalid vector component')
                    values.append(v)
                self.ws()
                if self.text[self.pos]==',':self.pos+=1;self.ws()
                elif self.text[self.pos]!='}':raise ValueError('Object separator absent')
            if self.pos>=len(self.text):raise ValueError('Unclosed object')
            self.pos+=1
            if values:out['$values']=values
            return out
        if c=='[':
            self.pos+=1;out=[];self.ws()
            while self.pos<len(self.text) and self.text[self.pos]!=']':
                out.append(self.value());self.ws()
                if self.text[self.pos]==',':self.pos+=1;self.ws()
                elif self.text[self.pos]!=']':raise ValueError('Array separator absent')
            if self.pos>=len(self.text):raise ValueError('Unclosed array')
            self.pos+=1;return out
        value,self.pos=self.decoder.raw_decode(self.text,self.pos);return value

def load(path):
    reader=_FullSerializer(read_text(Path(path), encoding='utf-8-sig'));data=reader.value();reader.ws()
    if reader.pos!=len(reader.text):raise ValueError('Trailing save content')
    refs={}
    def register(v):
        if isinstance(v,dict):
            if '$id' in v:refs[int(v['$id'])]=v
            for x in v.values():register(x)
        elif isinstance(v,list):
            for x in v:register(x)
    register(data)
    return data,refs

def _resolve(value,refs):
    seen=set()
    while isinstance(value,dict) and set(value)=={'$ref'}:
        key=value['$ref']
        if key in seen or key not in refs:raise ValueError('Unresolved/cyclic save reference')
        seen.add(key);value=refs[key]
    return value

def _list(value,refs):
    value=_resolve(value,refs)
    if isinstance(value,list):return value
    if not isinstance(value,dict):return []
    key='$pcontent' if '$pcontent' in value else '$rcontent'
    items=value.get(key,[])
    if not isinstance(items,list):raise ValueError('Invalid FullSerializer array')
    length=value.get('$plength' if key=='$pcontent' else '$rlength')
    if length is not None and length!=len(items):raise ValueError('FullSerializer array length mismatch')
    return items

def default_files():
    roots=game_dirs('Inscryption')   # every Steam library: other disks of a PC, the microSD card of a Deck
    files=[r/'SaveFile.gwsave' for r in roots if (r/'SaveFile.gwsave').is_file()]
    # Actual game SaveFolderPath is Application.dataPath + '/../': installation
    # roots above are primary. Also support a game installed inside its own prefix.
    if not files:
        for user in proton_user(APPID):
            drive_c=user.parents[1]
            if drive_c.is_dir():files.extend(drive_c.rglob('SaveFile.gwsave'))
    return files

def find(path_or_dir=None):
    if path_or_dir is None:return newest(default_files())
    p=Path(path_or_dir)
    if p.is_file():return p
    if not p.is_dir():return None
    main=p/'SaveFile.gwsave'
    return main if main.is_file() else newest(p.rglob('SaveFile.gwsave'))

def _stats(value,refs):
    """Missing stat entry is zero in actual GetStatValue, not missing save data."""
    T = localize(globals()["T"])
    value=_resolve(value,refs)
    if not isinstance(value,(dict,list)):return None
    result={meta['enum_name']:0 for meta in T['stat_types'].values()}
    seen=set()
    for row in _list(value,refs):
        row=_resolve(row,refs)
        key=str(row.get('type'))
        if key in seen:raise ValueError('Duplicate ascension stat')
        seen.add(key)
        if key in T['stat_types']:
            count=row.get('value')
            if type(count) is not int or count < 0:raise ValueError('Invalid ascension stat')
            result[T['stat_types'][key]['enum_name']]=count
    return result

def _run_summary(run,refs,seed=None):
    T = localize(globals()["T"])
    run=_resolve(run,refs)
    if not isinstance(run,dict):return None
    run=dict(run)
    for key in ('currency','skullTeeth'):
        if type(run.get(key)) is not int or run[key]<0:run[key]=None
    lives,maximum=run.get('playerLives'),run.get('maxPlayerLives')
    if type(lives) is not int or type(maximum) is not int or not 0<=lives<=maximum or maximum<=0:
        run['playerLives']=run['maxPlayerLives']=None
    deck=_resolve(run.get('playerDeck') or run.get('deck') or {},refs)
    ids=_list(deck.get('cardIds'),refs)
    names=[T['cards'].get(cid,{}).get('name') for cid in ids]
    replacements=[]
    for entry in _list(deck.get('cardIdModInfos'),refs):
        entry=_resolve(entry,refs)
        for mod in _list(entry.get('$v'),refs):
            mod=_resolve(mod,refs)
            if mod.get('nameReplacement'):replacements.append({'card_key':entry.get('$k'),'name':mod['nameReplacement']})
    nodes=_list((run.get('map') or {}).get('nodeData'),refs)
    node=next((_resolve(v,refs) for v in nodes if _resolve(v,refs).get('id')==run.get('currentNodeId')),None)
    return {**{k:run.get(k) for k in ('currency','skullTeeth','playerLives','maxPlayerLives','regionTier',
                                    'currentNodeId','completed','gaveUp','runIntroCompleted')},
            'regionOrder':_list(run.get('regionOrder'),refs),'seed':seed,
            'card_ids':ids,'deck_count':len(ids),'card_names':names,'card_name_replacements':replacements,
            'unknown_card_ids':[cid for cid,name in zip(ids,names) if name is None],
            'current_node':{k:node.get(k) for k in ('id','gridX','gridY')} if node else None}

def _read_data(data,refs,path):
    def check_finite(value):
        if isinstance(value,dict):
            for item in value.values():check_finite(item)
        elif isinstance(value,list):
            for item in value:check_finite(item)
        elif type(value) is float and not math.isfinite(value):raise ValueError('Nonfinite save value')
    check_finite(data)
    T = localize(globals()["T"])
    ascension=bool(data.get(T['ascension_flag'],False))
    label=T['ascension_label']['ru'] or T['ascension_label']['en']
    scene=data.get('currentScene')
    predicates={name:needle in str(scene or '').lower() for name,needle in T['scene_predicates'].items()}
    story_raw=_list((data.get('storyEvents') or {}).get('completedEvents'),refs)
    story=[T['story_event_enum'].get(str(x),x) for x in story_raw]
    dialogue=_list((data.get('dialogueData') or {}).get('eventData'),refs)
    asc=data.get('ascensionData') or {}
    run=_run_summary(asc.get('currentRun'),refs,asc.get('currentRunSeed'))
    can_continue=run is not None and isinstance(run['playerLives'],int) and run['playerLives']>0
    completion=T['story_completion']
    achievement_raw=_list(data.get('unlockedAchievements'),refs)
    achievement_ids=sorted({x for x in achievement_raw if str(x) in T['achievement_enum']})
    # Achievement 9 is granted at the START of the finale. On its own it does
    # not prove the ending was watched. ChapterSelectUnlocked is permanent and
    # is set with FullGameCompleted after the ending video; require both after
    # a chapter reset. The game also has a debug shortcut for chapter selection.
    full_event=completion['completed_event'] in story_raw
    permanent=completion['chapter_select_event'] in story_raw and completion['finale_achievement'] in achievement_ids
    story_completed=True if full_event or permanent else None
    basis='FullGameCompleted' if full_event else 'permanent_event_and_achievement' if permanent else None
    stats=asc.get('stats') or {}
    all_time=_stats(stats.get('allTimeStats'),refs)
    current_stats=_stats(stats.get('currentRunStats'),refs)
    level=asc.get('challengeLevel')
    challenges=_list(asc.get('activeChallenges'),refs)
    challenge_rows=[T['challenges'].get(str(x)) for x in challenges]
    unlocked=[tier for tier in T['unlock_schedule'] if isinstance(level,int) and tier['index']<level]
    gbc=data.get('gbcData') or {}
    currency=gbc.get('currency')
    if type(currency) is not int or currency<0:currency=None
    play_time=data.get('playTime')
    if type(play_time) not in (int,float) or play_time<0:play_time=None
    progress={'ascension_active':ascension,'mode_name':label if ascension else None,
              'saved_scene':scene,'saved_scene_predicates':predicates,
              'saved_scene_is_current':False if ascension else None,
              'play_seconds':play_time,'story_events_raw':story_raw,'story_events':story,
              'last_story_event_raw':story[-1] if story else None,
              'dialogue_events':dialogue,'dialogue_names_mapped':sum(v.get('eventId') in T['dialogue_events'] for v in dialogue),
              'last_new_dialogue_id_raw':dialogue[-1].get('eventId') if dialogue else None,
              'ascension_dialogue_events':_list((asc.get('dialogueData') or {}).get('eventData'),refs),
              'story_ever_completed':story_completed,'story_completion_basis':basis,
              'achievement_ids':achievement_ids,'achievements_count':len(achievement_ids),
              'achievements_total':T['achievement_total'],
              'current_run':_run_summary(data.get('currentRun'),refs),
              'ascension_run':run,'ascension_run_available':run is not None,
              'ascension_run_continue_available':can_continue,
              'ascension_stats':{'all_time':all_time,'current_run':current_stats},
              'ascension_challenge_level':level,'ascension_active_challenges':challenges,
              'ascension_active_challenge_names':[row['title']['name'] if row else None for row in challenge_rows],
              'ascension_active_challenge_points':sum(row['points'] for row in challenge_rows) if all(challenge_rows) else None,
              'ascension_unlocked_challenges':sorted({x for tier in unlocked for x in tier['challenges']}),
              'ascension_unlocked_bonus_cards':[x for tier in unlocked for x in tier['cards']],
              'ascension_conquered_challenges':_list(asc.get('conqueredChallenges'),refs),
              'ascension_conquered_starter_decks':_list(asc.get('conqueredStarterDecks'),refs),
              'gbc_cards_collected':_list(data.get('gbcCardsCollected'),refs),
              'gbc':{'currency':currency,'overworld_scene':gbc.get('overworldScene'),
                     'overworld_node':gbc.get('overworldNode'),'card_ids':_list((gbc.get('deck') or {}).get('cardIds'),refs)},
              'part3':_run_summary(data.get('part3Data'),refs)}
    facts=[]   # the mode is not a fact of its own, nor is a story finished long ago or the number of achievements
    place=chapter=None
    proven=['ascension_active']+(['mode_name','saved_scene_is_current'] if ascension else [])
    unproven=['act','place','chapter','objective','last_event','play_seconds','story_events',
              'dialogue_events','current_run','gbc','part3','ascension_challenge_level',
              'ascension_active_challenges','ascension_active_challenge_names','ascension_active_challenge_points',
              'ascension_unlocked_challenges','ascension_unlocked_bonus_cards','ascension_conquered_challenges',
              'ascension_conquered_starter_decks','gbc_cards_collected']
    def prove(*keys):
        for key in keys:
            if key in unproven:unproven.remove(key)
            if key not in proven:proven.append(key)
    if story_completed:
        proven+=['story_ever_completed','story_completion_basis']
    else:unproven+=['story_ever_completed','story_completion_basis']
    if 'unlockedAchievements' in data:   # the card already shows them in the line from Steam
        proven+=['achievements_count','achievements_total','achievement_ids']
    if ascension:
        proven+=['ascension_run_available','ascension_run_continue_available']
        if run is not None:
            proven += ['ascension_run.'+k for k in ('deck_count','currency','playerLives','maxPlayerLives') if run[k] is not None]
            if not run['unknown_card_ids'] and not run['card_name_replacements']:proven.append('ascension_run.card_names')
            else:unproven.append('ascension_run.card_names')
            unproven+=['ascension_run.'+k for k in ('regionTier','regionOrder','currentNodeId','current_node','seed','skullTeeth')]
        # The menu's own RunExists requires lives>0; never show a dead run as
        # current playable resources, and never fall back to the story branch.
        if can_continue and not run['completed'] and not run['gaveUp']:
            tier = run.get('regionTier')
            order = run.get('regionOrder')
            if isinstance(tier, int) and not isinstance(tier, bool) and isinstance(order, list) and 0 <= tier < len(order):
                region_idx = order[tier]
                if isinstance(region_idx, int) and not isinstance(region_idx, bool):
                    reg = (T.get('regions') or {}).get(str(region_idx))
                    if isinstance(reg, dict) and isinstance(reg.get('name'), str) and reg['name']:
                        place = reg['name']
                        run['region_name'] = place
                        prove('ascension_run.regionTier', 'ascension_run.regionOrder')
            facts.append(fact('book','Колода',ui("cards", n=run["deck_count"]), id='deck'))
            if isinstance(run['currency'],int):facts.append(fact('coin','Зубы',num(run['currency']), id='teeth'))
            if isinstance(run['playerLives'],int) and isinstance(run['maxPlayerLives'],int):
                facts.append(fact('heart','Жизни',f"{run['playerLives']} / {run['maxPlayerLives']}", id='lives'))
        # Between runs, and in the last fight, there is no region: the mode itself is where the player left off.
        place = place or label
        prove('place')
        # A won run adds its new challenges and its starter deck for good (Part1BossOpponent), and the level goes up by
        # one when the run carried enough challenge points (AscensionMenuScreens). Three stages of one playthrough
        # moved together: wins 0 -> 6 -> 7, challenges 0 -> 9 -> 10, decks 0 -> 4 -> 5, level 1 -> 7 -> 8.
        if isinstance(level,int) and not isinstance(level,bool) and 1<=level<=MAX_CHALLENGE_LEVEL+1:
            chapter=ui('challenge_level',n=min(level,MAX_CHALLENGE_LEVEL),total=MAX_CHALLENGE_LEVEL)
            prove('chapter','ascension_challenge_level')
        for icon,name,key,known in (('skull','Препятствия','challenges',CHALLENGES),
                                    ('book','Стартовые колоды','starter_decks',STARTER_DECKS)):
            conquered=progress['ascension_conquered_'+key]
            if conquered and len(set(conquered))==len(conquered) and known.issuperset(conquered):
                facts.append(fact(icon,name,f'{len(conquered)} / {len(known)}',id=key))
            prove('ascension_conquered_'+key)
        if all_time is not None and isinstance(all_time['Victories'],int) and all_time['Victories']>0:
            facts.append(fact('trophy','Победы',num(all_time['Victories']),id='wins'))
        if all_time is not None:
            # Only stats which actually change in the real 06.09 -> Deck series
            # get facts. Unchanging MostBones=30 stays debug.
            proven_stats={'Victories','Losses','BossesDefeated','CardsDrawn','MostDamageDealt','SquirrelsKilled',
                          'SacrificesMade','PeltsTraded','TeethPulled','MantisGodsPicked','Misplays'}
            for meta in T['stat_types'].values():
                name=meta['enum_name'];key='ascension_stats.all_time.'+name
                (proven if name in proven_stats else unproven).append(key)
                if name == 'MostDamageDealt':   # the one number worth a place on the card; the others are totals of failures
                    facts.append(fact('sword',meta['label']['name'],num(all_time[name]), id='most_damage_dealt'))
            unproven.append('ascension_stats.current_run')
    progress['resume_summary']=' · '.join(x for x in (ui('story_completed') if story_completed else None,label if ascension else None) if x) or None
    if progress['resume_summary']:proven.append('resume_summary')
    sources = {'deck': 'ascension_run.deck_count', 'teeth': 'ascension_run.currency',
               'lives': 'ascension_run.playerLives', 'challenges': 'ascension_conquered_challenges',
               'starter_decks': 'ascension_conquered_starter_decks', 'wins': 'ascension_stats.all_time.Victories',
               'most_damage_dealt': 'ascension_stats.all_time.MostDamageDealt'}
    return finish({'place':place,'chapter':chapter,'objective':None,'progress':progress,
                   'facts':facts,'fact_sources':{f['id']: sources[f['id']] for f in facts},
                   'proven':proven,'unproven':unproven},path,
                  extra=("starter_decks", "most_damage_dealt"))

def read(path_or_dir=None):
    path=find(path_or_dir)
    if path is None:return empty('Inscryption save not found')
    try:
        data,refs=load(path)
        if not isinstance(data,dict) or str(data.get('$type','')).split('|')[-1]!='SaveFile, Assembly-CSharp':
            return empty('The file is not an Inscryption SaveFile')
        return _read_data(data,refs,path)
    except (ValueError,OSError,IndexError,TypeError,AttributeError,KeyError,RecursionError) as e:
        return empty('Inscryption save could not be read: '+(type(e).__name__ if isinstance(e, OSError) else str(e)))

if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    print(json.dumps(read(sys.argv[1] if len(sys.argv)>1 else None),ensure_ascii=False,indent=2))
