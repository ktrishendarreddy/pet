import unittest
from chat import PERSONALITY_PROMPTS, FuguWorker

class ChatModuleTests(unittest.TestCase):
    def test_personality_prompts_exist(self):
        forms = ["gastly", "haunter", "gengar", "mega_gengar", "gigantamax_gengar"]
        for form in forms:
            self.assertIn(form, PERSONALITY_PROMPTS)
            self.assertTrue(len(PERSONALITY_PROMPTS[form]) > 0)
            
    def test_fugu_worker_initialization(self):
        worker = FuguWorker(
            api_key="test_key",
            model="fugu",
            system_prompt="system",
            messages=[{"role": "user", "content": "hello"}]
        )
        self.assertEqual(worker.api_key, "test_key")
        self.assertEqual(worker.model, "fugu")
        self.assertEqual(worker.system_prompt, "system")
        self.assertEqual(worker.messages, [{"role": "user", "content": "hello"}])

if __name__ == "__main__":
    unittest.main()
