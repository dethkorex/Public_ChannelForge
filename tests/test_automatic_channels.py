import unittest
from unittest import mock
from tests.creator_fixture import app


class AutomaticChannelTests(unittest.TestCase):
    def setUp(self):
        app.atomic_json(app.CONFIG_FILE,{"auto_publish_channels":False})
        app.atomic_json(app.CHANNELS_FILE,[])

    def test_creator_api_ignores_a_typed_number_and_automatically_assigns_a_free_slot(self):
        app.save_channel({"name":"Existing","number":"1","items":[{"id":"one"}]})
        handler=object.__new__(app.Handler)
        handler.path='/api/channels'
        handler.body=mock.Mock(return_value={"name":"Automatic","number":"9999999","items":[{"id":"two"}]})
        handler.send_json=mock.Mock()
        with mock.patch.object(app,'queue_channel_publication',return_value=False):handler.do_POST()
        status,result=handler.send_json.call_args.args
        self.assertEqual(status,200,result)
        self.assertEqual(result['channel']['number'],'2')

    def test_reordering_shifts_numbers_and_exports_without_resetting_programming_or_keys(self):
        rows=[app.save_channel({"name":str(n),"number":str(n),"items":[{"id":str(n),"title":str(n)}]}) for n in range(1,4)]
        before=app.CONFIG_FILE.read_bytes()
        app.PUBLISH_CHANGED.clear()
        result=app.reorder_channels([rows[2]['id'],rows[0]['id'],rows[1]['id']])
        self.assertEqual([(c['name'],c['number']) for c in result],[('3','1'),('1','2'),('2','3')])
        original={c['id']:c for c in rows}
        for row in result:
            self.assertEqual(row['schedule_anchor'],original[row['id']]['schedule_anchor'])
            self.assertEqual(row['items'],original[row['id']]['items'])
        public=app.public_channel_catalog(extended=True)['channels']
        self.assertEqual([(c['id'],c['number']) for c in public],[(c['id'],c['number']) for c in result])
        self.assertEqual(app.CONFIG_FILE.read_bytes(),before)
        self.assertTrue(app.PUBLISH_CHANGED.is_set())

    def test_registered_reorder_uses_only_directory_confirmed_owned_slots_and_rolls_back_failure(self):
        rows=[app.save_channel({"name":str(n),"number":str(n),"items":[{"id":str(n)}]}) for n in (1,3,7)]
        config={**app.config(),"auto_publish_channels":True,"creator_id":"a"*32,"creator_key":"b"*64}
        order=[rows[2]['id'],rows[0]['id'],rows[1]['id']]
        assigned=[dict(id=identity,number=str(number)) for identity,number in zip(order,(1,3,7))]
        with mock.patch.object(app,'config',return_value=config),mock.patch.object(app,'directory_request',return_value={'channels':assigned}) as request:
            result=app.reorder_channels(order)
            payload=request.call_args.args[2]
            self.assertTrue(payload['reorder'])
            self.assertEqual(payload['mode'],'automatic')
            self.assertEqual([c['number'] for c in result],['1','3','7'])
        saved=app.CHANNELS_FILE.read_bytes()
        with mock.patch.object(app,'config',return_value=config),mock.patch.object(app,'directory_request',side_effect=ValueError('Unavailable')):
            with self.assertRaisesRegex(ValueError,'Unavailable'):app.reorder_channels(list(reversed(order)))
        self.assertEqual(app.CHANNELS_FILE.read_bytes(),saved)

    def test_pending_registration_allocates_with_the_retained_registration_key(self):
        settings={**app.config(),"auto_publish_channels":True,"creator_id":"","creator_key":""}
        with mock.patch.object(app,'registration_key',return_value='c'*64),mock.patch.object(app,'directory_request',return_value={'channels':[{'id':'new','number':'9'}]}) as request:
            self.assertEqual(app.automatic_channel_assignments([{'id':'new','number':'9999'}],settings),{'new':'9'})
            self.assertEqual(request.call_args.args[1],'/v1/channel-numbers/allocate')
            self.assertEqual(request.call_args.args[3],'c'*64)
            self.assertEqual(request.call_args.args[2]['channels'],[{'id':'new'}])
