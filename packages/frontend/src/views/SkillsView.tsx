import { Page, Section, Sheet } from "../blocks/Page";
import { useProject } from "../live/projects";
import { AccessTo } from "./access";
import { ProjectHead } from "./ProjectHead";
import { SkillsCard } from "./SkillsCard";
import { Unknown } from "./Unknown";

/** The page with the skills that the agents of a project may load. */
export function SkillsView({ projectId }: { projectId: string }) {
  const { data: project, unknown } = useProject(projectId);
  if (unknown) return <Unknown what="project" />;
  if (project === null) return null;
  return (
    <AccessTo at={project}>
      <Page>
        <ProjectHead project={project} open="skills" />
        <Sheet slim>
          <Section title="Skills of the project" bare>
            <SkillsCard project={project} chosen={project.skills} />
          </Section>
        </Sheet>
      </Page>
    </AccessTo>
  );
}
