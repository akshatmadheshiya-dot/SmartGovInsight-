import unittest,io,os
os.environ['SMARTGOV_OFFICIAL_PIN']='test-only-pin'
from PIL import Image
from app import app,verify
class Tests(unittest.TestCase):
 def test_policy(self):
  m={'lat':19.,'lon':72.,'radius':100}
  self.assertEqual(verify(m,19.,72.,92)[1],'NEEDS_REVIEW')
  self.assertEqual(verify(m,19.,72.,10)[1],'LOCATION_VERIFIED')
  self.assertEqual(verify(m,20.,72.,10)[1],'LOCATION_MISMATCH')
  self.assertEqual(verify(m,None,None,None)[1],'NEEDS_REVIEW')
 def test_submission_review(self):
  c=app.test_client(); im=Image.new('RGB',(320,240),'blue'); b=io.BytesIO(); im.save(b,'JPEG'); b.seek(0)
  r=c.post('/api/evidence',data={'milestone_id':'1','photo':(b,'image.jpg'),'captured':'2026-10-12T00:00:00Z','lat':'19','lon':'72','accuracy':'10'},content_type='multipart/form-data');self.assertEqual(r.status_code,200,r.json);eid=r.json['id']
  self.assertEqual(c.post('/api/review/'+eid,json={'decision':'approve'}).status_code,403)
  self.assertEqual(c.post('/api/login',json={'pin':'test-only-pin'}).status_code,200)
  self.assertEqual(c.post('/api/review/'+eid,json={'decision':'approve','comments':'Looks good'}).status_code,200)
  self.assertEqual(c.get('/api/audits/'+eid).json[0]['previous'],'NEEDS_REVIEW')
  self.assertEqual(c.get('/api/evidence').status_code,200)
  self.assertEqual(c.get('/media/'+eid+'_watermarked.jpg').status_code,200)
if __name__=='__main__':unittest.main()
