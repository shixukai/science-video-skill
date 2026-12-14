# Layered environment A/B: Unitree G1 behind a shelf

This worked example tests whether a layered background communicates a real spatial
relationship better than a flattened plate. It is not a Skill requirement, a
production approval, or a test of autonomous restocking.

## Set up one controlled shot

1. Import the [pinned Unitree G1 visual meshes and articulated model](https://github.com/unitreerobotics/unitree_ros/tree/42af0795621533717003885bdcbe1c88266a1ce4/robots/g1_description) into a 3D scene. Preserve the mesh origins and joint transforms. Review the upstream [license](https://github.com/unitreerobotics/unitree_ros/blob/42af0795621533717003885bdcbe1c88266a1ce4/LICENSE) before redistributing assets.
2. Build a shelf endcap between the camera and the robot, a farther aisle or wall, and a floor that anchors them. Light the model and set together. Keyframe a small sideways camera move at a fixed viewing angle: the shelf edge should initially hide part of the robot and then uncover it.
3. Render the same robot sequence with alpha for both variants. Render overscanned near-shelf and far-aisle plates, retaining transparency around the shelf silhouette. Preserve the framing, lighting, floor treatment, and camera timing in both outputs.
4. **A, flat plate:** flatten the shelf and aisle into one background behind the robot. **B, layered:** composite far aisle, robot, then near shelf, from back to front. Project the environment plates with the same camera move at their respective depths; do not move the near layer by an arbitrary screen-space offset. Match the environment framing at the start before judging the reveal.
5. Export the crops side by side from the same timeline. Scrub the start, the reveal, and the end. Check that the near shelf shifts farther than a far landmark and that its silhouette masks the robot until the camera clears the edge. Reject changes in robot timing or a cut, fade, or mask discontinuity that fakes the reveal.

## What the reference run showed

The Blender reference run produced 60 frames at 1920 × 1080 and 30 fps. Near
the midpoint, the layered view first revealed the arm past the shelf edge, then
more of the body. In the flattened control the robot was drawn in front of the
shelf instead. This confirms the relative depth and occlusion in this shot;
it does not establish audience retention or production readiness. The set was
built for this experiment, not recorded in a store. The video and imported
meshes are intentionally not included in the repository.
