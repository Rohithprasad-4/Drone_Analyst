from analyst.index import FrameIndex
from analyst.qa import Agent, summary_sentence

DAY = ("00:00:00 Person standing near the main gate\n00:00:30 Person standing near the main gate\n"
       "00:01:00 Person standing near the main gate\n"
       "08:15 Blue Ford F150 enters the main gate\n08:40 Blue Ford F150 leaving the driveway\n"
       "15:40 Blue Ford F150 at the main gate\n11:08 A dog near the mailbox")


def agent(run, llm=None):
    a = run(DAY)
    return Agent(a, FrameIndex().add_analysis(a), llm)


def test_how_many_times_did_the_truck_enter(run):
    r = agent(run).answer("How many times did the blue truck enter?")
    assert "came 2 times" in r.text and "08:15" in r.text and "15:40" in r.text


def test_what_objects_were_in_the_video(run):
    r = agent(run).answer("What objects were in the video?")
    assert "Blue Ford F150" in r.text and "Dog" in r.text


def test_absent_object_is_a_clear_no_not_a_guess(run):
    assert agent(run).answer("Was there a bicycle?").text.startswith("No")
    assert agent(run).answer("Was there a dog?").text.startswith("Yes")


def test_zone_filter_is_respected(run):
    r = agent(run).answer("Where was the person seen at the main gate?")
    assert "00:00-00:01" in r.text and "Dog" not in r.text


def test_alerts_at_night(run):
    r = agent(run).answer("Any alerts at night?")
    assert "night" in r.text.lower() and "Recommended" in r.text


def test_what_happened_at_a_time(run):
    r = agent(run).answer("What happened at 08:15?")
    assert "entered at main gate" in r.text


def test_summary_is_one_sentence(run):
    s = summary_sentence(run(DAY))
    assert s.endswith(".") and "\n" not in s and "alert" in s


class FakeLLM:
    def __init__(self, reply="LLM says hello.", fail=False):
        self.reply, self.fail, self.prompts = reply, fail, []

    def complete(self, system, prompt):
        self.prompts.append(prompt)
        if self.fail:
            raise RuntimeError("quota")
        return self.reply


def test_llm_is_given_the_facts_and_its_answer_is_used(run):
    llm = FakeLLM("The truck came twice.")
    r = agent(run, llm).answer("How many times did the truck come?")
    assert r.used_llm and r.text == "The truck came twice."
    assert "EVENT LOG" in llm.prompts[0] and "Blue Ford F150" in llm.prompts[0]


def test_llm_failure_falls_back_to_the_rule_based_answer(run):
    r = agent(run, FakeLLM(fail=True)).answer("How many times did the truck come?")
    assert not r.used_llm and "came 2 times" in r.text and "unavailable" in r.note


def test_llm_summary_must_be_one_line_else_rule_based(run):
    r = agent(run, FakeLLM("line one\nline two")).summary()
    assert not r.used_llm
    assert agent(run, FakeLLM("One tidy sentence.")).summary().used_llm
