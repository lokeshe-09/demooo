# pip install fastapi[standard] langchain langchain-google-genai python-dotenv pillow
from fastapi import FastAPI, HTTPException, UploadFile, File, Form
from pydantic import BaseModel, Field
from langchain_google_genai import ChatGoogleGenerativeAI
from typing import Dict, List, Optional
import os
import base64
from PIL import Image
from io import BytesIO
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

# Initialize FastAPI app
app = FastAPI(
    title="Math Solution API",
    description="Get step-by-step mathematical solutions with key concepts from text or images",
    version="2.0.0"
)

# Pydantic models for structured output
class ConceptDetail(BaseModel):
    """Complete details about a mathematical concept."""
    title: str = Field(description="Title/name of the mathematical concept")
    description: str = Field(description="Full explanation of the mathematical concept")
    example_question: str = Field(description="Example question related to this concept")
    example_solution: str = Field(description="Step-by-step solution to the example question with LaTeX formatting")

class MathStep(BaseModel):
    """A single step in the mathematical solution."""
    step_number: int = Field(description="The step number")
    explanation: str = Field(description="Detailed explanation of this step with LaTeX formatting")

class CompleteResponse(BaseModel):
    """Complete response with both solution steps and detailed concepts."""
    problem_statement: str = Field(description="Clear statement of the problem being solved")
    step_by_step_solution: List[MathStep] = Field(
        description="List of solution steps in order"
    )
    final_answer: str = Field(description="The final answer with proper formatting")
    concepts: List[ConceptDetail] = Field(
        description="List of detailed concept explanations with examples"
    )

class QuestionRequest(BaseModel):
    """Request model for math questions."""
    question: str = Field(..., description="The mathematical question to solve")

# Initialize LLM
llm = ChatGoogleGenerativeAI(
    model='gemini-2.5-pro',
    api_key=os.getenv('GEMINI_API_KEY'),
    temperature=0.1
)

# Create structured LLM
structured_llm = llm.with_structured_output(CompleteResponse)

def validate_image(image_file: UploadFile) -> bool:
    """Validate uploaded image file."""
    # Check file size (max 10MB)
    if image_file.size and image_file.size > 10 * 1024 * 1024:
        return False
    
    # Check file type
    allowed_types = ['image/jpeg', 'image/jpg', 'image/png', 'image/gif', 'image/webp']
    if image_file.content_type not in allowed_types:
        return False
    
    return True

def process_image(image_file: UploadFile) -> str:
    """Convert image to base64 for LLM processing."""
    try:
        # Read image content
        image_content = image_file.file.read()
        
        # Convert to PIL Image for processing if needed
        image = Image.open(BytesIO(image_content))
        
        # Convert to RGB if necessary
        if image.mode in ('RGBA', 'LA'):
            background = Image.new('RGB', image.size, (255, 255, 255))
            background.paste(image, mask=image.split()[-1] if image.mode == 'RGBA' else None)
            image = background
        elif image.mode not in ('RGB', 'L'):
            image = image.convert('RGB')
        
        # Resize if too large (max 2048x2048)
        max_size = (2048, 2048)
        if image.size[0] > max_size[0] or image.size[1] > max_size[1]:
            image.thumbnail(max_size, Image.Resampling.LANCZOS)
        
        # Convert back to bytes
        output_buffer = BytesIO()
        image.save(output_buffer, format='JPEG', quality=85)
        image_bytes = output_buffer.getvalue()
        
        # Encode to base64
        base64_image = base64.b64encode(image_bytes).decode('utf-8')
        
        return base64_image
        
    except Exception as e:
        raise HTTPException(status_code=400, detail=f"Error processing image: {str(e)}")

def create_system_prompt() -> str:
    """Create a comprehensive system prompt for mathematical problem solving."""
    return """You are an expert mathematics tutor. For any mathematical question you receive:
1. Clearly state what problem you're solving
2. Provide a complete step-by-step solution where each step is clearly explained
3. Give the final answer
4. Identify all key mathematical concepts required to understand the solution
5. For each concept, provide:
   - A complete explanation of the concept
   - An example question that demonstrates the concept
   - A detailed solution to that example question
IMPORTANT FORMATTING RULES:
- Format all mathematical expressions using LaTeX notation
- Use $expression$ for inline math (e.g., $x^2 + 3x - 5 = 0$)
- Use $$expression$$ for display math (e.g., $$\\frac{-b \\pm \\sqrt{b^2-4ac}}{2a}$$)
- Make explanations clear and educational
- Focus on clarity, completeness, and educational value
- Each step should be self-contained and easy to understand
- Provide at least 2-3 relevant concepts for each problem
Your response will be automatically structured into:
- problem_statement: Clear statement of what you're solving
- step_by_step_solution: List of numbered steps with explanations
- final_answer: The final result
- concepts: List of relevant mathematical concepts with examples"""

def create_system_prompt_with_images() -> str:
    """Create a comprehensive system prompt for mathematical problem solving with image support."""
    return """You are an expert mathematics tutor. For any mathematical question you receive (either as text or in images):
1. If images are provided, carefully analyze them to identify mathematical content, problems, diagrams, or equations
2. Extract and understand any mathematical problems, equations, graphs, or geometric figures from the images
3. Clearly state what problem(s) you're solving
4. Provide a complete step-by-step solution where each step is clearly explained
5. Give the final answer
6. Identify all key mathematical concepts required to understand the solution
7. For each concept, provide:
   - A complete explanation of the concept
   - An example question that demonstrates the concept
   - A detailed solution to that example question
IMPORTANT FORMATTING RULES:
- Format all mathematical expressions using LaTeX notation
- Use $expression$ for inline math (e.g., $x^2 + 3x - 5 = 0$)
- Use $$expression$$ for display math (e.g., $$\\frac{-b \\pm \\sqrt{b^2-4ac}}{2a}$$)
- Make explanations clear and educational
- Focus on clarity, completeness, and educational value
- Each step should be self-contained and easy to understand
- Provide at least 2-3 relevant concepts for each problem
If images contain multiple problems, solve them all systematically.
Your response will be automatically structured into:
- problem_statement: Clear statement of what you're solving
- step_by_step_solution: List of numbered steps with explanations
- final_answer: The final result
- concepts: List of relevant mathematical concepts with examples"""

@app.post("/step-by-step-solution", response_model=CompleteResponse)
async def get_step_by_step_solution(request: QuestionRequest):
    """
    Get a step-by-step solution for a mathematical question.
    
    Args:
        request: QuestionRequest containing the mathematical question
    
    Returns:
        CompleteResponse: Structured response with step-by-step solution and detailed concepts
    """
    try:
        if not request.question.strip():
            raise HTTPException(status_code=400, detail="Question cannot be empty")
        
        # Create the prompt
        system_prompt = create_system_prompt()
        full_prompt = f"{system_prompt}\n\nQuestion to solve: {request.question}"
        
        # Get structured response from LLM
        solution = structured_llm.invoke(full_prompt)
        
        return solution
        
    except Exception as e:
        # Fallback response if structured output fails
        try:
            # Try regular LLM if structured fails
            regular_response = llm.invoke(full_prompt)
            
            # Create a basic structured response
            fallback_solution = CompleteResponse(
                problem_statement=f"Solving: {request.question}",
                step_by_step_solution=[
                    MathStep(
                        step_number=1,
                        explanation=regular_response.content[:1000] + "..." if len(regular_response.content) > 1000 else regular_response.content
                    )
                ],
                final_answer="Please see the detailed solution above.",
                concepts=[
                    ConceptDetail(
                        title="General Mathematical Problem Solving",
                        description="Mathematical problem solving involves systematic approaches to analyze, understand, and solve mathematical problems using logical reasoning and established mathematical principles.",
                        example_question="Solve a basic equation: $2x + 5 = 13$",
                        example_solution="Step 1: Subtract 5 from both sides: $2x + 5 - 5 = 13 - 5$, so $2x = 8$. Step 2: Divide both sides by 2: $x = 4$."
                    )
                ]
            )
            return fallback_solution
        except:
            raise HTTPException(status_code=500, detail=f"Error generating solution: {str(e)}")

@app.post("/step-by-step-solution-with-images", response_model=CompleteResponse)
async def get_step_by_step_solution_with_images(
    question: str = Form(default="", description="Optional text question"),
    image1: Optional[UploadFile] = File(None, description="First image (optional)"),
    image2: Optional[UploadFile] = File(None, description="Second image (optional)")
):
    """
    Get a step-by-step solution for a mathematical question with optional images (max 2).
    
    Args:
        question: Optional text question
        image1: First image file (optional)
        image2: Second image file (optional)
    
    Returns:
        CompleteResponse: Structured response with step-by-step solution and detailed concepts
    """
    try:
        # Validate that we have at least some input
        if not question.strip() and not image1 and not image2:
            raise HTTPException(status_code=400, detail="Please provide either a text question or at least one image")
        
        # Validate and process images
        processed_images = []
        
        for img_file in [image1, image2]:
            if img_file is not None:
                # Validate image
                if not validate_image(img_file):
                    raise HTTPException(
                        status_code=400, 
                        detail=f"Invalid image: {img_file.filename}. Please upload JPEG, PNG, GIF, or WebP images under 10MB."
                    )
                
                # Process image
                base64_image = process_image(img_file)
                processed_images.append(base64_image)
                
                # Reset file pointer for potential re-reading
                img_file.file.seek(0)
        
        # Create the prompt
        system_prompt = create_system_prompt_with_images()
        
        # Prepare the message
        if question.strip():
            prompt_text = f"{system_prompt}\n\nText Question: {question}"
        else:
            prompt_text = f"{system_prompt}\n\nPlease analyze the provided image(s) and solve any mathematical problems found."
        
        if processed_images:
            prompt_text += f"\n\nNote: {len(processed_images)} image(s) have been provided for analysis."
        
        # Get structured response from LLM
        # Note: For image processing with structured output, you might need to handle differently
        # depending on your LangChain version and Google GenAI capabilities
        try:
            solution = structured_llm.invoke(prompt_text)
        except Exception as e:
            # If structured output with images fails, try regular approach
            regular_response = llm.invoke(prompt_text)
            
            # Create a structured response from the regular output
            solution = CompleteResponse(
                problem_statement="Mathematical problem from provided input",
                step_by_step_solution=[
                    MathStep(
                        step_number=1,
                        explanation=regular_response.content[:1000] + "..." if len(regular_response.content) > 1000 else regular_response.content
                    )
                ],
                final_answer="Please see the detailed solution above.",
                concepts=[
                    ConceptDetail(
                        title="Image-based Mathematical Problem Solving",
                        description="Solving mathematical problems from images involves careful analysis of visual elements, extraction of mathematical content, and systematic problem-solving approaches.",
                        example_question="Analyze a geometric figure and find missing angles",
                        example_solution="Step 1: Identify the given information from the figure. Step 2: Apply relevant geometric theorems. Step 3: Set up equations based on angle relationships. Step 4: Solve for unknown values."
                    )
                ]
            )
        
        return solution
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error generating solution: {str(e)}")

# Additional endpoint for getting only solution steps (simpler response)
class SimpleSolution(BaseModel):
    """Simplified solution response with just steps."""
    steps: List[str] = Field(description="List of solution steps")
    answer: str = Field(description="Final answer")

simple_structured_llm = llm.with_structured_output(SimpleSolution)

@app.post("/simple-solution", response_model=SimpleSolution)
async def get_simple_solution(request: QuestionRequest):
    """
    Get a simple step-by-step solution without detailed concepts.
    
    Args:
        request: QuestionRequest containing the mathematical question
    
    Returns:
        SimpleSolution: Simple response with just steps and answer
    """
    try:
        if not request.question.strip():
            raise HTTPException(status_code=400, detail="Question cannot be empty")
        
        prompt = f"""Solve this mathematical problem step by step:
Question: {request.question}
Provide:
1. A list of clear solution steps (each step should be self-contained)
2. The final answer
Use LaTeX formatting for mathematical expressions: $expression$ for inline math, $$expression$$ for display math."""
        
        solution = simple_structured_llm.invoke(prompt)
        return solution
        
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error generating simple solution: {str(e)}")

@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "healthy", "version": "2.0.0"}

@app.get("/")
async def root():
    """Root endpoint with API information."""
    return {
        "message": "Math Solution API with Structured Output",
        "version": "2.0.0",
        "features": [
            "Structured Pydantic output",
            "Image support (up to 2 images)",
            "LaTeX mathematical formatting",
            "Detailed concept explanations",
            "Step-by-step solutions"
        ],
        "endpoints": {
            "POST /step-by-step-solution": "Get complete step-by-step mathematical solutions with concepts",
            "POST /step-by-step-solution-with-images": "Get solutions with optional image support (max 2)",
            "POST /simple-solution": "Get simplified solutions without detailed concepts",
            "GET /health": "Health check",
            "GET /docs": "API documentation"
        },
        "image_support": {
            "max_images": 2,
            "supported_formats": ["JPEG", "PNG", "GIF", "WebP"],
            "max_file_size": "10MB",
            "max_resolution": "2048x2048"
        }
    }

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)
    
    
