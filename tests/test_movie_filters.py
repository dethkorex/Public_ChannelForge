import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests.creator_fixture import app


ALLOWED = ['G', 'PG-13', 'TV-Y7-FV', 'TV-PG', 'TV-14', 'UK:15', 'FSK 16', '16+', 'MA15+', 'R16', '14A']
EXCLUDED = ['', 'Unrated', 'NR', 'Not Rated', 'R', 'TV-MA', 'NC-17', '17+', '18', 'R18', 'XXX', '8.5', '1.6']


class MovieFilterTests(unittest.TestCase):
    def test_kids_rating_is_consistent_in_studio_and_desktop_viewer(self):
        for value in ALLOWED:
            self.assertTrue(app.kids_movie_rating(value), value)
        for value in EXCLUDED:
            self.assertFalse(app.kids_movie_rating(value), value)
        import ChannelForge_TV as tv
        script = tv.HTML.split('function kidsMovieRating(', 1)[1].split('function studioGuideRows(', 1)[0]
        script = 'function kidsMovieRating(' + script
        script += '\nconst assert=require("node:assert/strict");\n'
        script += 'for(const x of '+json.dumps(ALLOWED)+')assert(kidsMovieRating(x),x);\n'
        script += 'for(const x of '+json.dumps(EXCLUDED)+')assert(!kidsMovieRating(x),x);\n'
        subprocess.run(['node', '-e', script], check=True, capture_output=True)
        self.assertIn('id="movie-kids"', tv.HTML)
        self.assertIn("$('#movie-kids').onclick", tv.HTML)

    def test_anime_tags_survive_duplicate_copies_without_classifying_western_animation(self):
        movies = [
            ('mine', {'id':'1','title':'Anime feature','year':'2001','type':'movie','genres':['Animation'],'content_rating':'PG'}),
            ('shared', {'id':'2','title':'Anime feature','year':'2001','type':'movie','genres':['Animation'],'tags':['Anime'],'content_rating':'PG'}),
            ('mine', {'id':'3','title':'Western cartoon','year':'2002','type':'movie','genres':['Animation'],'content_rating':'G'}),
            ('mine', {'id':'4','title':'Mature anime','year':'2003','type':'movie','genres':['Animation'],'tags':['Anime'],'content_rating':'R'}),
            ('mine', {'id':'5','title':'Unrated anime','year':'2004','type':'movie','genres':['Anime'],'content_rating':''}),
        ]
        with patch.object(app,'vault_movies',return_value=iter(movies)):
            records=list(app.unique_vault_movies())
        self.assertEqual(len(records),4)
        self.assertEqual(records[0][2]['id'],'1')
        self.assertIn('Anime', app.movie_genres(records[0][2]))
        self.assertNotIn('Anime', app.movie_genres(records[1][2]))
        with patch.object(app,'unique_vault_movies',return_value=iter(records)):
            result=app.search_public_vault('https://studio.example',{'genre':['Anime'],'kids_only':['1']},0,1)
        self.assertEqual(result['total'],1)
        self.assertEqual(result['items'][0]['title'],'Anime feature')
        self.assertIsNone(result['next_offset'])
        self.assertEqual(result['movie_filters_version'],1)
        self.assertTrue(app.anime_movie({'genres':['Animation'],'tags':app.media_search_tags([],['Animation'],['Japan'])}))
        self.assertFalse(app.anime_movie({'genres':['Animation'],'tags':app.media_search_tags([],['Animation'],['United States'])}))

    def test_desktop_kids_filter_skips_empty_older_catalog_pages(self):
        import ChannelForge_TV as tv
        helper='async function fetchMoviePage('+tv.HTML.split('async function fetchMoviePage(',1)[1].split('function changeMovieFilters(',1)[0]
        script='''const assert=require('node:assert/strict');const vaultKidsOnly=true;
const movieEndpoint=(c,n)=>String(n),movieRecords=(c,page)=>page.items.filter(x=>x.allowed);
const requested=[];async function json(url){requested.push(Number(url));return Number(url)<48?{items:[{allowed:false}],next_offset:Number(url)+24}:{items:[{allowed:true}],next_offset:null}}
'''+helper+'''(async()=>{const result=await fetchMoviePage({},0,new AbortController());assert.deepEqual(requested,[0,24,48]);assert(result.items[0].allowed)})().catch(e=>{console.error(e);process.exitCode=1});'''
        subprocess.run(['node','-e',script],check=True,capture_output=True)

    @unittest.skipUnless(shutil.which('javac') and shutil.which('java'), 'Java compiler unavailable')
    def test_android_rating_policy_matches_shared_classifications(self):
        source=Path(__file__).resolve().parents[1]/'tv/firetv/app/src/main/java/tv/channelforge/viewer/MovieRatings.java'
        cases=[(v,True) for v in ALLOWED]+[(v,False) for v in EXCLUDED]
        with tempfile.TemporaryDirectory() as temp:
            runner=Path(temp)/'MovieRatingsCheck.java'
            assertions='\n'.join('if(MovieRatings.kidsOnly('+json.dumps(v)+')!='+str(ok).lower()+')throw new AssertionError('+json.dumps(v)+');' for v,ok in cases)
            runner.write_text('package tv.channelforge.viewer; public class MovieRatingsCheck { public static void main(String[] args){'+assertions+'}}',encoding='utf-8')
            subprocess.run(['javac','-d',temp,str(source),str(runner)],check=True,capture_output=True)
            subprocess.run(['java','-cp',temp,'tv.channelforge.viewer.MovieRatingsCheck'],check=True,capture_output=True)
