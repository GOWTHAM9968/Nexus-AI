import os
from unittest.mock import patch
from test_cloud import CloudTest
import web_app
class LaunchTest(CloudTest):
    def test_launch_quota(self):
        with patch.dict(os.environ,{'NEXUS_DAILY_LIMIT':'0'}):
            self.assertIn('Daily AI request limit reached',self.work('ai',consent='yes').text)
        self.assertIn('AI attempts: 0 / 30',self.client.get('/').text)
    def test_launch_admin_feedback(self):
        self.assertEqual(self.client.get('/admin').status_code,403)
        self.assertIn('Feedback received',self.client.post('/feedback',data={'token':self.token,'message':'<script>test</script>'},headers=self.origin).text)
        with patch.object(web_app,'is_admin',return_value=True):
            r=self.client.get('/admin'); self.assertIn('&lt;script&gt;test',r.text); self.assertNotIn('<script>test',r.text)
    def test_launch_password(self):
        r=self.client.post('/password',data={'token':self.token,'old':'test-password-unique','new':'new-test-password-unique'},headers=self.origin)
        self.assertIn('Sign in or create an account',r.text)
    def test_launch_database_gate(self):
        with patch.dict(os.environ,{'NEXUS_REQUIRE_DATABASE':'1'}):
            self.assertEqual(self.client.get('/').status_code,503)
