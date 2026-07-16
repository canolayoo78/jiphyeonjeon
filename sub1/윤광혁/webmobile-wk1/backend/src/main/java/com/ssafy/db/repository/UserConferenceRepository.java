/*
 * Decompiled with CFR 0.152.
 * 
 * Could not load the following classes:
 *  org.springframework.data.jpa.repository.JpaRepository
 *  org.springframework.stereotype.Repository
 */
package com.ssafy.db.repository;

import com.ssafy.db.entity.UserConference;
import java.util.List;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.stereotype.Repository;

@Repository
public interface UserConferenceRepository
extends JpaRepository<UserConference, Long> {
    public List<UserConference> findByConferenceId(Long var1);

    public List<UserConference> findByUserId(Long var1);

    public boolean existsByConferenceIdAndUserId(Long var1, Long var2);

    public void deleteByConferenceIdAndUserId(Long var1, Long var2);

    public void deleteByUserId(Long var1);

    public void deleteByConferenceId(Long var1);
}

