"""Language changes preserve calibration state and remain explicit at export."""
import ast,json,re,sys,tempfile,time,unittest
from pathlib import Path
from unittest.mock import patch
from w3cal.i18n import EN,msg,translate,load_language,save_language,project_kelvin
from w3cal.calibration import calibrate
from w3cal.photos import homography,NAMES
from test_multilight import shots

class TranslationTests(unittest.TestCase):
    def test_preferences_and_corrupt_file_fallback(self):
        with tempfile.TemporaryDirectory() as directory:
            path=Path(directory)/'settings.json'
            with patch('w3cal.i18n.system_language',return_value='en'):
                self.assertEqual(load_language(path),'en')
                for language in ('zh','en'):
                    save_language(language,path);self.assertEqual(load_language(path),language)
                for data in ('{broken','[]','{"language":"missing"}'):
                    path.write_text(data,encoding='utf-8');self.assertEqual(load_language(path),'en')
    def test_legacy_and_language_neutral_projects(self):
        for value in (None,'仅对齐左右眼','不选择光源色温','Match eyes only'):
            self.assertIsNone(project_kelvin(value))
        for value in (4500,'4500 K'):self.assertEqual(project_kelvin(value),4500)
        for value in (True,4500.7,'4500 invalid','English',1500):
            with self.assertRaises(ValueError):project_kelvin(value)
    def test_errors_and_parameterized_report_messages(self):
        for fn,args in ((calibrate,([],)),(homography,([[0,0]],))):
            try:fn(*args)
            except ValueError as error:
                self.assertRegex(str(translate(error,'zh')),'[\u3400-\u9fff]')
                self.assertNotRegex(str(translate(error,'en')),'[\u3400-\u9fff]')
            else:self.fail('Expected validation error')
        value=msg('{0} 排除低信噪/剪切色块：{1}','sample.MPO','1,24')
        self.assertEqual(translate(value,'en'),'sample.MPO: excluded noisy or clipped patches: 1,24')
        self.assertEqual(translate(translate(value,'en'),'zh'),value)
    def test_all_source_messages_have_english_translations(self):
        root=Path(__file__).resolve().parents[1]/'w3cal'
        for path in root.glob('*.py'):
            if path.name in ('_messages.py','i18n.py'):continue
            for node in ast.walk(ast.parse(path.read_text(encoding='utf-8'))):
                if not isinstance(node,ast.Call) or not node.args:continue
                name=node.func.attr if isinstance(node.func,ast.Attribute) else getattr(node.func,'id','')
                key=node.args[0]
                if name in ('t','msg') and isinstance(key,ast.Constant) and isinstance(key.value,str) and re.search('[\u3400-\u9fff]',key.value):
                    self.assertIn(key.value,EN,(path.name,node.lineno))
        for name in NAMES:self.assertNotRegex(translate(name,'en'),'[\u3400-\u9fff]')

@unittest.skipUnless(sys.platform=='win32','Windows desktop UI')
class LanguageSwitchTests(unittest.TestCase):
    def test_switch_keeps_state_and_saves_neutral_projects(self):
        from w3cal.app import App
        with tempfile.TemporaryDirectory() as directory:
            prefs=Path(directory)/'settings.json';project=Path(directory)/'project.json'
            a=App(language='zh',preferences_path=prefs)
            try:
                samples=shots();a.added(samples);a.list.current(1)
                a.kelvin.set('4500 K');a.version.set('1.25');a.destination.set(directory)
                result=calibrate(samples);self.assertTrue(result['report']['passed']);a.analyzed(result)
                a.preview_list.current(1);a.exported(Path(directory)/'output');a.show_stage(2)
                original_right=result['right'].tobytes();original_corners=json.dumps([s['corners']for s in a.shots])
                for language in ('en','zh','en'):
                    a.set_language(language);a.update();a.redraw();a.update()
                    self.assertIs(a.result,result);self.assertEqual(a.result['right'].tobytes(),original_right)
                    self.assertEqual(json.dumps([s['corners']for s in a.shots]),original_corners)
                    self.assertEqual(a.list.current(),1);self.assertEqual(a.preview_list.current(),1)
                    self.assertEqual(a.stage,2);self.assertEqual(a.kelvin.get(),'4500 K');self.assertEqual(a.version.get(),'1.25')
                    self.assertEqual(a.last_output,str(Path(directory)/'output'));self.assertEqual(a.destination.get(),directory)
                    self.assertEqual(load_language(prefs),language)
                    if language=='en':
                        self.assertEqual(a.primary['text'],'Open output folder')
                        self.assertNotRegex(a.status.get(),'[\u3400-\u9fff]')
                        with patch.object(a,'text_dialog') as dialog:a.details_dialog()
                        self.assertNotRegex(dialog.call_args.args[1],'[\u3400-\u9fff]')
                with patch('w3cal.app.filedialog.asksaveasfilename',return_value=str(project)):a.save_project()
                doc=json.loads(project.read_text(encoding='utf-8'));self.assertEqual(doc['schema'],'w3cal-project-3');self.assertEqual(doc['kelvin'],4500)
                a.kelvin.set(a.t('仅对齐左右眼'))
                with patch('w3cal.app.filedialog.asksaveasfilename',return_value=str(project)):a.save_project()
                self.assertIsNone(json.loads(project.read_text(encoding='utf-8'))['kelvin'])
                a.busy=True;a.sync();a.set_language('zh');self.assertEqual(a.language,'en');self.assertEqual(str(a.language_box['state']),'disabled')
            finally:a.destroy()
