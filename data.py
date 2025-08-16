import requests
import csv
import os
import json
import re
import base64

class QuestionAnswers:
    def __init__(self, fastapi_url: str = "http://localhost:8000"):
        self.fastapi_url = fastapi_url

    def Ai_Explaination(self, class_nums, question, question_image_binary):
        # Use new FastAPI for concepts
        solution_data = self._get_complete_solution(question, question_image_binary)
        
        if solution_data:
            concepts_data = solution_data.get('concepts', [])
            concepts = []
            
            for concept_data in concepts_data:
                concepts.append({
                    "concept": concept_data.get('title', ''),
                    "explanation": concept_data.get('description', ''),
                    "example": concept_data.get('example_question', ''),
                    "chapter": "",  # FastAPI doesn't provide chapter info
                    "application": concept_data.get('example_solution', ''),
                })
            
            return concepts
        return []

    def Ai_Explaination_step_by_step(self, class_nums, question, question_image_binary):
        # Use new FastAPI for step-by-step solution
        solution_data = self._get_complete_solution(question, question_image_binary)
        
        if solution_data:
            step_by_step = solution_data.get('step_by_step_solution', [])
            steps = []
            
            for step_data in step_by_step:
                if isinstance(step_data, dict):
                    step_text = step_data.get('explanation', '')
                    if step_text:
                        steps.append(step_text)
                elif isinstance(step_data, str):
                    steps.append(step_data)
            
            return steps
        return []

    def _get_complete_solution(self, question, question_image_binary=""):
        try:
            # If we have an image, use the image endpoint
            if question_image_binary and question_image_binary.strip():
                return self._call_image_api(question, question_image_binary)
            else:
                return self._call_text_api(question)
        except Exception as e:
            print(f"❌ Error in _get_complete_solution: {e}")
            return None

    def _call_text_api(self, question):
        url = f"{self.fastapi_url}/step-by-step-solution"
        data = {"question": question}
        
        try:
            response = requests.post(
                url, 
                json=data, 
                headers={'Content-Type': 'application/json'},
                timeout=60
            )
            
            if response.status_code == 200:
                return response.json()
            else:
                print(f"❌ FastAPI returned status {response.status_code}")
                print(f"❌ Response: {response.text}")
                return None
        except Exception as e:
            print(f"❌ Error calling FastAPI: {e}")
            return None

    def _call_image_api(self, question, question_image_binary):
        url = f"{self.fastapi_url}/step-by-step-solution-with-images"
        
        try:
            # Prepare form data
            data = {'question': question} if question.strip() else {}
            
            # Handle image data
            files = {}
            if question_image_binary:
                try:
                    # Decode base64 to binary
                    image_binary = base64.b64decode(question_image_binary)
                    files = {'image1': ('question_image.jpg', image_binary, 'image/jpeg')}
                except Exception as img_error:
                    print(f"⚠️ Image processing error: {img_error}")
                    return self._call_text_api(question)
            
            response = requests.post(url, data=data, files=files, timeout=60)
            
            if response.status_code == 200:
                return response.json()
            else:
                print(f"❌ FastAPI image endpoint returned status {response.status_code}")
                return None
        except Exception as e:
            print(f"❌ Error calling FastAPI image endpoint: {e}")
            return None

qa_handler = QuestionAnswers()

base_url = "https://autogen.aieducator.com"
login_url = f"{base_url}/login/"
question_update_url = f"{base_url}/question-access-csv/"

session = requests.Session()
login_data = {"username": "admin", "password": "Orcalex@54321"}

print("🔐 Logging in...")
login_response = session.post(login_url, json=login_data)

if login_response.status_code == 200:
    print("✅ Login successful.")
    csrf_token = session.cookies.get('csrftoken') or session.get(base_url).cookies.get('csrftoken')

    if csrf_token:
        question_data = {
            "class_id": "8",
            "subject_id": "2",
            "topic_id": "13"
        }

        headers = {
            'X-CSRFToken': csrf_token,
            'Content-Type': 'application/json',
            'Referer': base_url
        }

        print("📤 Requesting questions...")
        response = session.get(question_update_url, json=question_data, headers=headers)

        if response.status_code == 200:
            print("✅ Questions received.")
            data = response.json()
            questions = data.get('questions', [])

            if questions:
                class_id = question_data["class_id"]
                subject_id = question_data["subject_id"]
                topic_id = question_data["topic_id"]
                filename = f"{class_id}_{subject_id}_{topic_id}.csv"

                with open(filename, mode='w', newline='', encoding='utf-8') as csvfile:
                    fieldnames = ['id', 'question', 'question_image', 'step_by_step_solution', 'concepts']
                    writer = csv.DictWriter(csvfile, fieldnames=fieldnames)
                    writer.writeheader()

                    for q in questions:
                        question_id = q.get('id')
                        question_text = q.get('question')
                        question_image = q.get('question_image') or ""

                        try:
                            print(f"🧠 Processing question ID {question_id}...")
                            step_solution = qa_handler.Ai_Explaination_step_by_step(
                                int(class_id), question_text, question_image
                            )
                            concepts = qa_handler.Ai_Explaination(
                                int(class_id), question_text, question_image
                            )

                            writer.writerow({
                                'id': question_id,
                                'question': question_text,
                                # 'question_image': question_image,
                                'step_by_step_solution': json.dumps(step_solution, ensure_ascii=False),
                                'concepts': json.dumps(concepts, ensure_ascii=False)
                            })

                        except Exception as e:
                            print(f"❌ Error processing question ID {question_id}: {e}")
                            continue

                print(f"✅ CSV saved: {os.path.abspath(filename)}")

            else:
                print("⚠ No questions in response.")
        else:
            print(f"❌ Failed to fetch questions: {response.status_code}")
            print(response.text)
        
        upload_url = f"{base_url}/answer-csv/"  

        try:
            print(f"⬆ Uploading {filename} to update database...")

            with open(filename, 'rb') as f:
                files = {'csv_file': (filename, f, 'text/csv')}
                upload_headers = {
                    'X-CSRFToken': csrf_token,
                    'Referer': base_url
                }

                upload_response = session.post(upload_url, files=files, headers=upload_headers)

            if upload_response.status_code == 200:
                print(f"✅ Database updated with data from {filename}")
                print("📝", upload_response.json())
            else:
                print(f"❌ Failed to upload CSV: {upload_response.status_code}")
                print("Response:", upload_response.text)

        except Exception as e:
            print(f"🚨 Error uploading CSV: {e}")
           
else:
    print(f"❌ Login failed: {login_response.status_code}")
    print(login_response.text)

print("🏁 Done.")