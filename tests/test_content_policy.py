import unittest
from unittest.mock import patch
from tests.creator_fixture import app


class ContentPolicyTests(unittest.TestCase):
    def test_explicit_metadata_blocks_pornography_without_blocking_mainstream_mature_films(self):
        for item in ({'content_rating':'XXX'}, {'content_rating':'US:X'}, {'genres':['Pornography']},
                     {'tags':'Hentai'}, {'IsAdult':True}, {'content_rating':'R18'}):
            with self.subTest(item=item): self.assertTrue(app.prohibited_adult_media(item))
        for item in ({'title':'xXx','content_rating':'PG-13'}, {'content_rating':'R'},
                     {'content_rating':'TV-MA','genres':['Adult Animation']}, {'content_rating':'NC-17'},
                     {'content_rating':'R18+'}, {'title':'Sex Education'}, {'adult':False}):
            with self.subTest(item=item): self.assertFalse(app.prohibited_adult_media(item))

    def test_existing_channel_cannot_bypass_policy_and_start_an_encoder(self):
        prohibited={'title':'Flagged fixture','type':'movie','source':'local','content_rating':'XXX','duration_ms':60000}
        with patch.object(app.subprocess,'Popen') as launch:
            with self.assertRaises(ValueError): app.scheduled_items({'items':[prohibited]})
            self.assertFalse(app.has_guide_programming({'items':[prohibited]}))
        launch.assert_not_called()

    def test_cached_rewind_and_direct_movie_lookup_apply_same_policy(self):
        with patch.object(app,'cached_plex_movies',return_value=[{'title':'Allowed','type':'movie','content_rating':'R','source':'plex'}, {'title':'Blocked','type':'movie','content_rating':'XXX','source':'plex'}]), patch.object(app,'channels',return_value=[]):
            self.assertEqual([item['title'] for _,item in app.vault_movies()],['Allowed'])


if __name__=='__main__':unittest.main()
